"""The no-Docker runner (deploy/host/): config merging, secret files, the gateway's path mapping and the service entry text."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import importlib.util
import json
import stat
import sys
__all__ = ['HostRunnerTests']
HOST = ROOT / 'deploy' / 'host'  # noqa: F405


def _load(name):
    """Import deploy/host/<name>.py under a private module name (plain names like `config` would clash with other code)."""
    sys.path.insert(0, str(HOST))
    try:
        spec = importlib.util.spec_from_file_location('host_' + name, HOST / (name + '.py'))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(HOST))


class HostRunnerTests(unittest.TestCase):  # noqa: F405
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())  # noqa: F405
        self.cfg_path = self.tmp / 'cfg.json'
        self.cfg_path.write_text(json.dumps({'port': 9001, 'data_dir': str(self.tmp / 'd'), 'secrets_dir': str(self.tmp / 's')}))

    def test_config_merges_over_the_defaults_and_resolves_the_origin(self):
        cfg = _load('config').load(self.cfg_path)
        self.assertEqual((cfg['host'], cfg['port'], cfg['origin']), ('127.0.0.1', 9001, 'http://localhost:9001'))
        self.assertFalse(any(k.startswith('_') for k in cfg))
        self.cfg_path.write_text(json.dumps({'origin': 'https://hub.example.org/'}))
        self.assertEqual(_load('config').load(self.cfg_path)['origin'], 'https://hub.example.org')

    def test_secrets_are_created_once_and_a_new_code_replaces_only_the_code(self):
        cfg = _load('config').load(self.cfg_path); files = _load('secrets_files')
        self.assertTrue(files.ensure(cfg)); token, code = files.token_path(cfg).read_text(), files.read_code(cfg)
        self.assertRegex(code, r'^([A-Z2-9]{5}-){3}[A-Z2-9]{5}$')
        self.assertGreaterEqual(len(token.strip()), 48)
        self.assertFalse(files.ensure(cfg)); self.assertEqual((files.token_path(cfg).read_text(), files.read_code(cfg)), (token, code))
        again = files.new_code(cfg); self.assertNotEqual(again, code); self.assertEqual(files.token_path(cfg).read_text(), token)
        if os.name != 'nt':  # noqa: F405
            self.assertEqual(stat.S_IMODE(files.code_path(cfg).stat().st_mode), 0o600)

    def test_the_hub_accepts_the_generated_code_format(self):
        from hubweb import first_run
        cfg = _load('config').load(self.cfg_path); files = _load('secrets_files'); files.ensure(cfg)
        with unittest.mock.patch.dict(os.environ, {'AI_SETUP_CODE_FILE': str(files.code_path(cfg))}):  # noqa: F405
            self.assertTrue(first_run.enabled())

    def test_gateway_maps_public_paths_to_the_hubs_own(self):
        gw = _load('gateway_app'); m = gw.map_path
        self.assertEqual([m(p) for p in ('/ai/', '/ai/oauth/setup', '/ai/mcp', '/ai/remote/rpc', '/ai/remote/blob/ab', '/healthz')],
                         ['/', '/oauth/setup', '/mcp', '/api/rpc', '/api/blob/ab', '/healthz'])
        self.assertEqual(m('/.well-known/oauth-authorization-server/ai'), '/.well-known/oauth-authorization-server')
        self.assertEqual(m('/.well-known/oauth-protected-resource/ai/mcp'), '/.well-known/oauth-protected-resource')
        self.assertEqual([m(p) for p in ('/', '/ai', '/aix/y', '/api/rpc', '/mcp', '/oauth/setup')], [None] * 6)  # nothing outside /ai is reachable

    def test_gateway_serves_through_the_hub_and_sets_the_callers_address(self):
        from starlette.testclient import TestClient
        gw = _load('gateway_app'); http = TestClient(gw.app, follow_redirects=False, raise_server_exceptions=False)
        self.assertEqual((http.get('/').status_code, http.get('/').headers['location']), (302, '/ai/'))
        self.assertEqual(http.get('/nope').status_code, 404); self.assertEqual(http.get('/api/rpc').status_code, 404)
        self.assertEqual(http.get('/healthz').json(), {'ok': True})
        self.assertEqual(http.post('/ai/remote/rpc', json={'op': 'list_projects', 'args': {}}).status_code, 401)  # anonymous, through /api/rpc
        self.assertEqual(http.post('/ai/mcp').status_code, 401)
        scope = gw._with_real_ip({'client': ('203.0.113.9', 5), 'headers': [(b'x-real-ip', b'6.6.6.6'), (b'host', b'x')]}, '/x')
        self.assertEqual([v for k, v in scope['headers'] if k == b'x-real-ip'], [b'203.0.113.9'])  # a client-supplied value is dropped

    def test_service_text_names_the_run_command_and_writes_only_where_told(self):
        service = _load('service'); service.HERE = self.tmp
        with unittest.mock.patch.object(Path, 'home', return_value=self.tmp):  # noqa: F405
            text = service.install_text(self.cfg_path)
        self.assertIn('host.py', (self.tmp / 'aihub-host.cmd').read_text() if os.name == 'nt' else (self.tmp / '.config/systemd/user/aihub-host.service').read_text())  # noqa: F405
        self.assertIn('schtasks' if os.name == 'nt' else 'systemctl', text)  # noqa: F405
