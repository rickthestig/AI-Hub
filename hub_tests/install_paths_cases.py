"""Installing: the client a new computer gets from the portal, from the download to a saved project; the names agents may use for a hub on the
network; and what a package ships (its links, setup.py and the compose files its guides name)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import io
import re
import subprocess
import sys
import urllib.request
import zipfile
__all__ = ['ClientDownloadTests', 'ExtraHostTests', 'HostInstallTests', 'PackageContentsTests', 'RecoveryKeyWordsTests']


def _free_port():
    with socket.socket() as s:  # noqa: F405
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def _gateway():
    """deploy/host/gateway_app.py: the /ai/ paths a real install answers on, in front of this suite's hub."""
    spec = importlib.util.spec_from_file_location('install_gateway_app', ROOT / 'deploy' / 'host' / 'gateway_app.py')  # noqa: F405
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ClientDownloadTests(unittest.TestCase):  # noqa: F405
    """Connect devices, Add a computer: the ZIP the page offers must be all a new computer needs."""
    @classmethod
    def setUpClass(cls):
        import uvicorn
        import device_bundle
        from starlette.responses import JSONResponse
        gateway = _gateway().app

        async def app(scope, receive, send):   # the hub's MCP part starts once per process, for the end-to-end server: here it is answered for (HostInstallTests asks a real one)
            if scope['type'] == 'http' and scope['path'] == '/ai/mcp':
                return await JSONResponse({'jsonrpc': '2.0', 'id': 1, 'result': {'serverInfo': {'name': 'x'}}})(scope, receive, send)
            await gateway(scope, receive, send)
        cls.uv = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=0, log_level='warning', lifespan='off'))
        cls.thread = threading.Thread(target=cls.uv.run, daemon=True); cls.thread.start()  # noqa: F405
        while not (cls.uv.started and cls.uv.servers and cls.uv.servers[0].sockets):
            time.sleep(0.02)  # noqa: F405
        cls.origin = 'http://127.0.0.1:%d' % cls.uv.servers[0].sockets[0].getsockname()[1]
        cls.patch = unittest.mock.patch.object(device_bundle, 'ORIGIN', cls.origin); cls.patch.start()  # noqa: F405

    @classmethod
    def tearDownClass(cls):
        cls.patch.stop(); cls.uv.should_exit = True; cls.thread.join(10)

    def setUp(self):
        self.home = Path(tempfile.mkdtemp()); self.tools = self.home / 'tools'; self.tools.mkdir()  # noqa: F405
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(('AIHUB_', 'AI_', 'CLAUDE', 'CODEX', 'OPENCODE'))}  # noqa: F405
        self.env.update(HOME=str(self.home), USERPROFILE=str(self.home), NO_PROXY='*', PYTHONDONTWRITEBYTECODE='1', PATH='/usr/bin:/bin' if os.name != 'nt' else os.environ['PATH'])  # noqa: F405

    def get(self, path, token='web-secret'):
        request = urllib.request.Request(self.origin + path, headers={'Authorization': 'Bearer ' + token} if token else {})
        try:
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=30) as answer:
                return answer.status, answer.read(), dict(answer.headers)
        except urllib.error.HTTPError as error:
            return error.code, error.read(), dict(error.headers)

    def client(self, *args, cwd=None):
        done = subprocess.run([sys.executable, str(self.tools / 'aihub.py'), *args], cwd=cwd or self.tools, env=self.env, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
        return done.returncode, done.stdout + done.stderr

    def page(self):
        return (ROOT / 'static' / 'index.html').read_text(encoding='utf-8')  # noqa: F405

    def test_from_the_pages_download_to_a_saved_project(self):
        card = self.page().split('id="add-computer"', 1)[1].split('</article>', 1)[0]
        link = re.search(r'<a class="button" href="(client/[^"]+)" download>', card).group(1)
        status, data, _ = self.get('/ai/' + link)
        self.assertEqual(status, 200)
        zipfile.ZipFile(io.BytesIO(data)).extractall(self.tools)
        self.assertIn('python3 aihub.py setup', card)
        running = subprocess.Popen([sys.executable, str(self.tools / 'aihub.py'), 'setup'], cwd=self.tools, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, stdin=subprocess.DEVNULL)
        shown, code = '', None
        while not code:
            line = running.stdout.readline(); shown += line
            if not line:
                self.fail('setup stopped before it showed a code:\n' + shown)
            code = re.search(r'^\s+([A-Z0-9]{4}-[A-Z0-9]{4})\s*$', line)
        from hubweb import device_signin
        device_signin.device_code_approve(code.group(1), name='New computer ' + tag(), mode='publish')  # noqa: F405
        rest, _ = running.communicate(timeout=60); self.assertEqual(running.returncode, 0, shown + rest); self.assertIn('Enrolled', rest)
        app = self.home / 'my-app'; app.mkdir(); (app / 'a.txt').write_text('hello')
        name = 'From a ZIP ' + tag()  # noqa: F405
        self.assertEqual(self.client('init', name, '--create', cwd=app)[0], 0)
        code, out = self.client('push', '--summary', 'First save', cwd=app); self.assertEqual(code, 0, out)
        project = json.loads((app / '.aihub' / 'state.json').read_text())['project']  # noqa: F405
        self.assertEqual(store.get_project(project)['revision'], 1)  # noqa: F405
        code, out = self.client('doctor', cwd=app); self.assertEqual(code, 0, out)

    def test_the_zip_holds_the_whole_client_and_no_key_and_goes_only_to_who_may_download(self):
        status, data, headers = self.get('/ai/client/aihub-client.zip'); self.assertEqual(status, 200)
        archive = zipfile.ZipFile(io.BytesIO(data)); names = archive.namelist()
        package = {p.relative_to(ROOT / 'client').as_posix() for p in (ROOT / 'client/aihubclient').rglob('*.py')}  # noqa: F405
        self.assertLessEqual(package | {'aihub.py', 'modelswitch.py', 'opencode-plugin.js', 'SETUP.md', 'README.txt'}, set(names))
        self.assertNotIn('KEY.txt', names)
        self.assertFalse([n for n in names if re.search(rb'aih_[A-Za-z0-9_-]{30,}|web-secret', archive.read(n))])
        self.assertIn(self.origin + '/ai', archive.read('aihub.py').decode())
        readme = archive.read('README.txt').decode()
        for words in ('py aihub.py setup', 'python3 aihub.py setup', 'Windows', 'macOS', 'Linux', self.origin + '/ai/'):
            self.assertIn(words, readme)
        self.assertEqual(self.get('/ai/client/aihub-client.zip')[2]['etag'], headers['etag'])
        device = store.tokens_create('zip ' + tag())['token']  # noqa: F405
        for token in ('', 'wrong', device):   # the same answer as for the single file
            self.assertEqual(self.get('/ai/client/aihub-client.zip', token)[0], self.get('/ai/client/aihub.py', token)[0], token[:4])
            self.assertIn(self.get('/ai/client/aihub-client.zip', token)[0], (401, 403))

    def test_a_lone_aihub_py_says_what_to_do_and_fetches_its_modules_once_it_has_a_key(self):
        (self.tools / 'aihub.py').write_bytes(self.get('/ai/client/aihub.py')[1])
        config = self.home / '.config/ai-hub/config.json'
        for args in (('setup',), ('setup', '--key-file', 'KEY.txt'), ('update',), ('doctor',)):
            code, out = self.client(*args); self.assertEqual(code, 1, out)
            self.assertIn('Download the client (ZIP)', out); self.assertIn(self.origin + '/ai/', out); self.assertNotIn('run aihub.py setup, then', out); self.assertNotIn('Traceback', out)
        config.parent.mkdir(parents=True); config.write_text(json.dumps({'url': self.origin + '/ai'}))   # noqa: F405  what a setup that was cut off leaves: an address and no key
        code, out = self.client('doctor'); self.assertEqual(code, 1); self.assertIn('Download the client (ZIP)', out)
        config.write_text(json.dumps({'url': self.origin + '/ai', 'token': store.tokens_create('lone ' + tag())['token'], 'enrolled': 1}))  # noqa: F405
        code, out = self.client('doctor'); self.assertEqual(code, 0, out)
        self.assertTrue((self.tools / 'aihubclient' / 'cli.py').is_file())

    def test_the_key_zip_says_to_keep_the_folder_whole(self):
        import device_bundle
        made = device_bundle.create_device_bundle('Keyed ' + tag())  # noqa: F405
        archive = zipfile.ZipFile(io.BytesIO(base64.b64decode(made['zip_base64'])))  # noqa: F405
        readme = archive.read('README.md').decode()
        self.assertNotIn('Give the receiving coding agent `aihub.py`, `SETUP.md`, and `KEY.txt`', readme)
        for words in ('py aihub.py setup --key-file KEY.txt', 'python3 aihub.py setup --key-file KEY.txt', '`aihubclient` folder'):
            self.assertIn(words, readme)
        archive.extractall(self.tools)
        code, out = self.client('setup', '--key-file', 'KEY.txt'); self.assertEqual(code, 0, out); self.assertIn('Enrolled', out)


class ExtraHostTests(unittest.TestCase):  # noqa: F405
    """AI_EXTRA_HOSTS: the names agents may use for the hub besides its own address."""
    def test_names_are_read_and_nothing_that_would_switch_the_check_off(self):
        from hubweb import extra_hosts
        self.assertEqual(extra_hosts.parse(''), ([], []))
        self.assertEqual(extra_hosts.parse('NAS.lan, 192.168.1.5:8790 ,[fd00::1]'),
                         (['NAS.lan', 'NAS.lan:*', 'nas.lan', 'nas.lan:*', '192.168.1.5:8790', '[fd00::1]', '[fd00::1]:*'], []))
        self.assertEqual(extra_hosts.parse('*, *:*, http://x, a/b, :8790, a b'), ([], ['*', '*:*', 'http://x', 'a/b', ':8790', 'a b']))
        with unittest.mock.patch.dict(os.environ, {'AI_EXTRA_HOSTS': ''}):  # noqa: F405
            self.assertEqual(extra_hosts.allowed(), [])   # the default: only the hub's own addresses

    def test_the_client_says_why_agents_are_refused_under_another_name(self):
        from starlette.responses import JSONResponse, Response
        import uvicorn
        answers = {'code': 421}

        async def hub(scope, receive, send):   # a hub that knows this computer's key and refuses its address for MCP
            if scope['type'] != 'http':
                return
            if scope['path'] == '/ai/mcp':
                return await Response('Invalid Host header', status_code=answers['code'])(scope, receive, send)
            await JSONResponse({'client': 'aihub-1'})(scope, receive, send)
        uv = uvicorn.Server(uvicorn.Config(hub, host='127.0.0.1', port=0, log_level='critical', lifespan='off'))
        thread = threading.Thread(target=uv.run, daemon=True); thread.start()  # noqa: F405
        while not (uv.started and uv.servers and uv.servers[0].sockets):
            time.sleep(0.02)  # noqa: F405
        try:
            home = Path(tempfile.mkdtemp()); port = uv.servers[0].sockets[0].getsockname()[1]  # noqa: F405
            config = home / 'config.json'; config.write_text(json.dumps({'url': f'http://127.0.0.1:{port}/ai', 'token': 'aih_x', 'enrolled': 1}))  # noqa: F405
            env = dict(os.environ, AIHUB_CONFIG=str(config), HOME=str(home), NO_PROXY='*')  # noqa: F405
            run = lambda *a, **k: subprocess.run([sys.executable, str(ROOT / 'client/aihub.py'), *a], cwd=home, env=env, capture_output=True, text=True, timeout=60, **k)  # noqa: F405,E731
            done = run('doctor'); self.assertEqual(done.returncode, 1); self.assertIn('Authenticated', done.stdout)
            for words in ('127.0.0.1', 'extra_hosts', 'AI_EXTRA_HOSTS', 'docs/other-computers.md'):
                self.assertIn(words, done.stderr)
            asked = json.dumps({'jsonrpc': '2.0', 'id': 7, 'method': 'initialize', 'params': {}}) + '\n'  # noqa: F405
            answer = json.loads(run('mcp', '--agent', 'claude', input=asked).stdout)  # noqa: F405
            self.assertEqual(answer['id'], 7); self.assertIn('extra_hosts', answer['error']['message'])
            answers['code'] = 404
            self.assertIn('/mcp', run('doctor').stderr)
        finally:
            uv.should_exit = True; thread.join(10)


@unittest.skipIf(os.name == 'nt', 'permissions and the paths of a Linux or macOS install')  # noqa: F405
class HostInstallTests(unittest.TestCase):  # noqa: F405
    """A hub without Docker, really run: names on the network, who may read its files, updating it and replacing its folder."""
    def setUp(self):
        self.home = Path(tempfile.mkdtemp()).resolve(); self.folder = self.home / 'hub'; self.port = _free_port()  # noqa: F405
        self.addCleanup(shutil_rmtree, self.home)
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(('AIHUB_', 'AI_', 'WEB_TOKEN', 'PUBLIC_', 'XDG_'))}  # noqa: F405
        self.env.update(HOME=str(self.home), NO_PROXY='*', PYTHONDONTWRITEBYTECODE='1')
        self.data = self.home / '.ai-hub' / 'data'

    def copy(self, to, version=None, broken=False):
        """The hub's source, as an unpacked download, without the parts a running hub does not read."""
        import shutil
        shutil.copytree(ROOT, to, ignore=shutil.ignore_patterns('.git', '.aihub', '__pycache__', 'hub_tests', 'desktop', 'images', 'audits', 'pending', 'backups', 'update.json', 'portal_tests', 'demo'))  # noqa: F405
        for path in [to, *to.rglob('*')]:   # the deploy gate's source is read-only
            path.chmod(0o755 if path.is_dir() else 0o644)
        (to / 'release').mkdir(exist_ok=True); (to / 'release/build_package.py').touch()   # a package has no build script: this is the source's kind of folder
        if version:
            text = (to / 'server.py').read_text(encoding='utf-8')
            text = re.sub(r"^VERSION='[^']+'", f"VERSION='{version}'", text, flags=re.M)
            (to / 'server.py').write_text(text + ('\nraise SystemExit("this version does not start")\n' if broken else ''), encoding='utf-8')
        return to

    def settings(self, place, **more):
        place.parent.mkdir(parents=True, exist_ok=True)
        place.write_text(json.dumps(dict(port=self.port, **more)))  # noqa: F405

    def host(self, *words, folder=None):
        return subprocess.run([sys.executable, str((folder or self.folder) / 'deploy/host/host.py'), *words], env=self.env, cwd=self.home, capture_output=True, text=True, timeout=60)

    def start(self):
        hub = subprocess.Popen([sys.executable, str(self.folder / 'deploy/host/host.py'), 'run'], env=self.env, cwd=self.home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (hub.kill(), hub.wait(10)) if hub.poll() is None else None)
        for _ in range(300):
            try:
                self.ask('/healthz', None); return hub
            except OSError:
                self.assertIsNone(hub.poll(), 'the hub stopped'); time.sleep(0.1)  # noqa: F405
        self.fail('the hub did not start')

    def ask(self, path, host, body=None, token='x'):
        import http.client
        conn = http.client.HTTPConnection('127.0.0.1', self.port, timeout=20)
        headers = {'Content-Type': 'application/json', 'Accept': 'application/json, text/event-stream', 'Authorization': 'Bearer ' + token, **({'Host': host} if host else {})}
        conn.request('POST' if body else 'GET', path, json.dumps(body) if body else None, headers)  # noqa: F405
        answer = conn.getresponse(); answer.read(); conn.close()
        return answer.status

    def in_hub(self, code):
        """Run code against this hub's own database, as a program beside it."""
        done = subprocess.run([sys.executable, '-c', 'import store\n' + code], env=dict(self.env, AI_DATA=str(self.data)), cwd=self.folder, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1500:])
        return done.stdout.strip()

    def test_names_on_the_network_need_the_owners_word_and_files_are_the_owners_only(self):
        import stat
        self.copy(self.folder); self.settings(self.home / '.ai-hub/config.json')
        (self.data / 'backups').mkdir(parents=True); self.data.chmod(0o755)
        for name in ('ai-hub.sqlite3', 'backups/old.sqlite3'):
            (self.data / name).write_bytes(b''); (self.data / name).chmod(0o644)
        first = {'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {'protocolVersion': '2025-06-18', 'capabilities': {}, 'clientInfo': {'name': 'x', 'version': '1'}}}
        hub = self.start()
        key = self.in_hub("print(store.tokens_create('lan')['token'])")
        self.assertEqual([self.ask('/ai/mcp', h, first, key) for h in (f'127.0.0.1:{self.port}', f'nas.lan:{self.port}', '100.64.0.7')], [200, 421, 421])
        wrong = [str(p.relative_to(self.data)) for p in [self.data, *self.data.glob('*.sqlite3*'), *(self.data / 'backups').rglob('*')] if stat.S_IMODE(p.stat().st_mode) & 0o077]
        self.assertEqual(wrong, []); self.assertEqual(stat.S_IMODE(self.data.stat().st_mode), 0o700)
        client = self.home / 'client.json'; client.write_text(json.dumps({'url': f'http://127.0.0.1:{self.port}/ai', 'token': self.in_hub("print(store.tokens_create('its own')['token'])"), 'enrolled': 1}))  # noqa: F405
        done = subprocess.run([sys.executable, str(self.folder / 'client/aihub.py'), '--config', str(client), 'doctor'], env=self.env, cwd=self.home, capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr); self.assertIn('MCP OK', done.stdout)
        hub.terminate(); hub.wait(20)
        self.settings(self.home / '.ai-hub/config.json', extra_hosts=['nas.lan'])
        self.start()
        self.assertEqual([self.ask('/ai/mcp', h, first, key) for h in (f'127.0.0.1:{self.port}', f'nas.lan:{self.port}', '100.64.0.7')], [200, 200, 421])

    def test_settings_live_beside_the_data_and_the_old_place_still_counts(self):
        self.copy(self.folder)
        old = self.folder / 'deploy/host/config.json'; self.settings(old)
        beside = self.home / '.ai-hub/config.json'
        self.assertIn(str(beside), self.host('init').stdout)
        self.assertEqual(json.loads(beside.read_text())['port'], self.port)  # noqa: F405
        self.assertNotIn(str(beside), self.host('init').stdout)   # said once
        old.write_text(json.dumps(dict(port=self.port, backup_keep=9))); self.host('init')  # noqa: F405
        self.assertEqual(json.loads(beside.read_text())['backup_keep'], 9)  # noqa: F405
        old.unlink()   # what replacing the source folder does
        self.assertEqual(json.loads(self.host('settings').stdout)['port'], self.port)  # noqa: F405
        beside.write_text(json.dumps(dict(port=1)))  # noqa: F405  someone's own settings: never written over
        self.settings(old); self.host('init'); self.assertEqual(json.loads(beside.read_text()), {'port': 1})  # noqa: F405
        second = self.home / 'second'; self.settings(old, data_dir=str(second / 'data'))   # a second hub must not hand its settings to the first
        said = self.host('init').stdout
        self.assertIn('--config ' + str(second / 'ai-hub-config.json'), said); self.assertEqual(json.loads(beside.read_text()), {'port': 1})  # noqa: F405

    def test_setup_run_again_on_a_used_folder_does_not_take_your_changes_for_the_hubs_files(self):
        import contextlib
        import io as text
        sys.path.insert(0, str(ROOT / 'deploy/setup'))  # noqa: F405
        try:
            import record
        finally:
            sys.path.remove(str(ROOT / 'deploy/setup'))  # noqa: F405
        self.copy(self.folder, '7.0.0'); self.assertFalse(record.used(self.folder))
        (self.folder / '.env').write_text('AI_HUB_DOMAIN=a.b.c'); (self.folder / 'notes.txt').write_text('mine'); self.assertTrue(record.used(self.folder))
        shell = unittest.mock.Mock(dry=False, root=self.folder)  # noqa: F405
        with contextlib.redirect_stdout(text.StringIO()): record.remember(shell, 'domain', not record.used(self.folder))
        self.assertTrue((self.folder / 'update.json').is_file()); self.assertFalse(list(self.folder.glob('backups/updates/**/installed.json')))

    def test_update_installs_checks_and_rolls_back_a_hub_without_docker(self):
        sys.path.insert(0, str(ROOT))  # noqa: F405
        try:
            from updater.tests import helpers
            from updater import config, versions
        finally:
            sys.path.remove(str(ROOT))  # noqa: F405
        self.copy(self.folder, '7.0.0'); self.settings(self.home / '.ai-hub/config.json')
        sys.path.insert(0, str(ROOT / 'deploy/setup'))  # noqa: F405
        try:
            import record
            import io as text
            import contextlib
            shell = unittest.mock.Mock(dry=False, root=self.folder)  # noqa: F405
            with contextlib.redirect_stdout(text.StringIO()):
                record.remember(shell, 'host')
        finally:
            sys.path.remove(str(ROOT / 'deploy/setup'))  # noqa: F405
        github = helpers.FakeGitHub(); self.addCleanup(github.close)
        config.save(self.folder, dict(repo='o/r', api=github.url, health_timeout_seconds=60))
        self.assertEqual(self.host('init').returncode, 0)
        self.in_hub("store.create_project('Kept')")

        def release(version, sha, broken=False):
            new = self.copy(self.home / ('new-' + version), version, broken)
            (new / 'SOURCE.json').write_text('{}'); github.publish_commit(sha, new, self.home); (new / 'SOURCE.json').unlink()
            github.publish_tree(sha, new); github.raw(f'/codeload/{sha}', helpers.zip_folder(new, self.home / 'n.zip', top='o-r-1'))
            github.json('/repos/o/r/releases/latest', {'tag_name': version, 'name': version, 'assets': [{'name': 'ai-workspace-hub-test.zip', 'url': github.url + '/never'}]})
            github.json(f'/repos/o/r/commits/{version}', {'sha': sha})
            github.raw(f'/repos/o/r/contents/server.py?ref={version}', (new / 'server.py').read_bytes())

        def update(*words):
            done = subprocess.run([sys.executable, 'update.py', *words], cwd=self.folder, env=self.env, capture_output=True, text=True, timeout=180)
            return done.returncode, done.stdout + done.stderr
        release('7.1.0', 'a' * 40)
        running = self.start()
        code, out = update('apply'); self.assertEqual(code, 1, out); self.assertIn('Stop it first', out); self.assertEqual(versions.read(self.folder)['version'], '7.0.0')
        running.terminate(); running.wait(20)
        code, out = update('apply'); self.assertEqual(code, 0, out)
        self.assertEqual(versions.read(self.folder)['version'], '7.1.0'); self.assertIn('host.py run', out)
        self.assertNotIn('changes made here', out)   # an untouched download holds no changes of yours
        self.assertEqual(self.in_hub("print(sum(p['name']=='Kept' for p in store.list_projects()))"), '1')
        with self.assertRaises(OSError):
            self.ask('/healthz', None)   # started only to check it
        release('7.2.0', 'b' * 40, broken=True)
        self.in_hub("store.create_project('Later')")
        code, out = update('apply'); self.assertEqual(code, 1, out); self.assertIn('Rolled back', out)
        self.assertEqual(versions.read(self.folder)['version'], '7.1.0')
        self.assertEqual(self.in_hub("print(sum(p['name'] in ('Kept','Later') for p in store.list_projects()))"), '2')


class RecoveryKeyWordsTests(unittest.TestCase):  # noqa: F405
    """The owner is told to write the recovery key down while they are still setting up, and where it is."""
    def test_first_run_and_the_setup_guide_say_it_and_link_where(self):
        from hubweb import setup_guide, setup_page
        page = setup_page.page(True); end = page.split('id="s-more"', 1)[1].split('</section>', 1)[0]
        self.assertIn('recovery key', end); self.assertIn('href="../#settings/security/main"', end)
        self.assertLess(end.index('recovery key'), end.index('id="more-done"'))
        settings = (ROOT / 'static/js/settings-page.js').read_text(encoding='utf-8')  # noqa: F405
        self.assertIn("'settings-encryption':'main'", settings)   # the address opens the part of Settings that holds the panel
        with store.connect() as c:  # noqa: F405
            before = c.execute("SELECT value FROM meta WHERE key='offsite_key_saved'").fetchone()
        try:
            for value, words in ((None, 'Not written down yet'), ('1', 'Written down')):
                with store.connect() as c:  # noqa: F405
                    c.execute("DELETE FROM meta WHERE key='offsite_key_saved'")
                    if value: c.execute("INSERT INTO meta(key,value) VALUES('offsite_key_saved',?)", (value,))
                step = [s for s in setup_guide.setup_guide()['steps'] if s['id'] == 'safety'][0]
                self.assertIn(['Recovery key', words], [list(x) for x in step['now']])
                self.assertIn(['Write down the recovery key', '../#settings/security/main'], [list(x) for x in step['links']])
        finally:
            with store.connect() as c:  # noqa: F405
                c.execute("DELETE FROM meta WHERE key='offsite_key_saved'")
                if before: c.execute("INSERT INTO meta(key,value) VALUES('offsite_key_saved',?)", (before[0],))


@unittest.skipUnless((ROOT / 'release' / 'build_package.py').is_file(), 'a package carries no build script')  # noqa: F405
class PackageContentsTests(unittest.TestCase):  # noqa: F405
    """What the downloaded package holds: every page its pages link, and the other ways to run the hub that its guides name."""
    @classmethod
    def setUpClass(cls):
        import contextlib
        import runpy
        cls.build = runpy.run_path(str(ROOT / 'release/build_package.py'))  # noqa: F405
        cls.out = Path(tempfile.mkdtemp())  # noqa: F405
        with contextlib.redirect_stdout(io.StringIO()):
            cls.build['build'](cls.out / 'x', None, False)
        cls.package = cls.out / 'x' / 'ai-workspace-hub-test'

    @classmethod
    def tearDownClass(cls):
        shutil_rmtree(cls.out)

    def test_a_link_to_a_page_that_is_not_there_stops_the_build(self):
        folder = Path(tempfile.mkdtemp()); (folder / 'docs').mkdir(); dead = self.build['dead_links']  # noqa: F405
        (folder / 'docs/a.md').write_text('# A\n')
        (folder / 'README.md').write_text('[a](docs/a.md#x) [web](https://x.y/z.md) [here](#top) `[code](no.md)`\n```\n[code](no.md)\n```\n![picture](docs/images/no.png)\n')
        self.assertEqual(dead(folder), [])
        (folder / 'docs/a.md').write_text('[b](b.md) and [`c`](../c.md "C")\n[up](../../outside.md)\n<a href="d.md">d</a>')
        self.assertEqual(dead(folder), [('docs/a.md', 'b.md'), ('docs/a.md', '../c.md'), ('docs/a.md', '../../outside.md'), ('docs/a.md', 'd.md')])
        self.assertEqual(dead(self.package), [])
        shutil_rmtree(folder)

    def test_every_guide_ships_and_the_builders_own_pages_do_not(self):
        from hubweb import help_docs
        self.assertEqual(set(self.build['DOCS_INTERNAL']) | {'design'}, set(help_docs.HELP_INTERNAL))
        guides = {p.name for p in (ROOT / 'docs').glob('*.md') if help_docs.help_group('docs/' + p.name)}  # noqa: F405
        shipped = {p.name for p in (self.package / 'docs').glob('*.md')}
        self.assertEqual(shipped, guides | {'design.md'}); self.assertIn('start-from-backup.md', shipped); self.assertIn('full-backups.md', shipped)

    def test_the_other_ways_to_run_the_hub_are_in_it(self):
        for name in ('setup.py', 'compose.standalone.yaml', 'deploy/setup/choices.json', 'deploy/setup/record.py', 'deploy/standalone/init.sh', 'deploy/standalone/Caddyfile',
                     'deploy/standalone/env.example', 'deploy/host/host.py', 'updater/host_stack.py', 'hubweb/extra_hosts.py', 'docs/other-computers.md'):
            self.assertTrue((self.package / name).is_file(), name)
        self.assertIn("'ai-hub:8790'", (self.package / 'server.py').read_text(encoding='utf-8'))   # the name compose.standalone.yaml's gateway asks for
        readme = (self.package / 'README.md').read_text(encoding='utf-8')
        self.assertIn('setup.py host', readme); self.assertNotIn('Only you sign in to the portal', readme)
        done = subprocess.run([sys.executable, 'setup.py', '--dry-run', 'local'], cwd=self.package, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr); self.assertIn(str(self.package), done.stdout); self.assertNotIn('build_package', done.stdout)
        done = subprocess.run([sys.executable, 'setup.py', '--dry-run', 'host'], cwd=self.package, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr); self.assertIn('update.json', done.stdout); self.assertFalse((self.package / 'update.json').exists())

    def test_a_list_of_files_in_the_hubs_source_is_not_believed(self):
        """MANIFEST.sha256 and SOURCE.json are the package's, written by each build. Old copies at the root of the source made an update take
        untouched files for changed ones."""
        sys.path.insert(0, str(ROOT))  # noqa: F405
        try:
            from updater import install_state
        finally:
            sys.path.remove(str(ROOT))  # noqa: F405
        with tempfile.TemporaryDirectory() as folder:  # noqa: F405
            Path(folder, 'a.txt').write_text('a'); Path(folder, 'MANIFEST.sha256').write_text('0' * 64 + '  a.txt\n')  # noqa: F405
            self.assertEqual(install_state.current(folder, 'source')['files'], {})   # a list at the root of the source is not believed
        self.assertTrue((self.package / 'MANIFEST.sha256').is_file() and (self.package / 'SOURCE.json').is_file())


def shutil_rmtree(folder):
    import shutil
    shutil.rmtree(folder, ignore_errors=True)
