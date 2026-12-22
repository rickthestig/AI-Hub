"""Docker workers keep themselves up to date (hub 1.136.0, client aihub-1.66.0; hubstore/worker_deploy.py, docs/worker-updates.md), and a
custom OpenCode config or key file is tested before any worker uses it (hubstore/opencode_config_test.py, docs/opencode-config.md)."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import hashlib, json, shutil, tempfile, time, unittest
from pathlib import Path
from unittest import mock
import store
from hubstore import worker_deploy as wd, worker_status, opencode_config_test as oct, opencode_setup as oc
from hubstore.policy import Forbidden
from hubweb import clients, operations
from hub_tests.teamwork_users_cases import single
__all__ = ['WorkerStackFilesTests', 'WorkerAutoUpdateTests', 'OpenCodeConfigTestTests']
ROOT = Path(__file__).resolve().parents[1]
REPORT = dict(ready=True, profiles=['python'], reason='ready', cpus=4, memory_mb=4096, load=None, opencode_stack=True, required_review=True)


class _Stack(unittest.TestCase):
    """A temporary copy of deploy/opencode, so a test can change it."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        shutil.copytree(ROOT / 'deploy' / 'opencode', self.tmp / 'opencode', ignore=shutil.ignore_patterns('__pycache__'))
        patcher = mock.patch.object(wd, 'WORKER_STACK_DIR', self.tmp / 'opencode')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)


class WorkerStackFilesTests(_Stack):
    def setUp(self):
        super().setUp()
        self.key = store.tokens_create('Stack worker ' + tag())['id']

    def test_a_computer_gets_the_files_and_only_what_changed(self):
        out = store.worker_stack_files(self.key)
        self.assertIn('Dockerfile', out['files']); self.assertIn('compose.yaml', out['files']); self.assertIn('provision.py', out['files'])
        self.assertFalse(any('__pycache__' in n for n in out['files']))
        self.assertEqual(out['files']['aihub-shot']['mode'], 0o755); self.assertEqual(out['files']['compose.yaml']['mode'], 0o644)
        text = out['files']['start.mjs']['text']
        self.assertEqual(hashlib.sha256(text.encode()).hexdigest(), out['files']['start.mjs']['sha256'])
        have = {n: f['sha256'] for n, f in out['files'].items()}
        again = store.worker_stack_files(self.key, have=have)
        self.assertFalse(any('text' in f for f in again['files'].values()))
        self.assertEqual((again['version'], again['image']), (out['version'], out['image']))
        self.assertTrue(again['auto'])

    def test_the_image_version_moves_only_with_the_image_files(self):
        first = store.worker_stack_files(self.key)
        (self.tmp / 'opencode' / 'compose.yaml').write_text((self.tmp / 'opencode' / 'compose.yaml').read_text() + '\n# local\n')
        second = store.worker_stack_files(self.key)
        self.assertNotEqual(first['version'], second['version']); self.assertEqual(first['image'], second['image'])
        (self.tmp / 'opencode' / 'start.mjs').write_text((self.tmp / 'opencode' / 'start.mjs').read_text() + '\n// x\n')
        third = store.worker_stack_files(self.key)
        self.assertNotEqual(second['image'], third['image'])
        self.assertEqual(wd.worker_stack_version(), {'version': third['version'], 'image': third['image']})

    def test_only_a_computer_key_may_ask(self):
        with self.assertRaises(Forbidden): store.worker_stack_files('web')
        with self.assertRaises(ValueError): store.worker_stack_files(self.key, have=['x'])
        self.assertIn('worker_stack_files', operations.DEVICE)
        self.assertIn('worker_updates_get', operations.ADMIN); self.assertIn('worker_updates_set', operations.ADMIN)


class WorkerAutoUpdateTests(_Stack):
    def setUp(self):
        super().setUp()
        single()
        self.key = store.tokens_create('Docker worker ' + tag())['id']
        self.fp = 'fp' + tag()
        with store.connect() as c:
            c.execute('UPDATE tokens SET enrolled=?,fingerprint=? WHERE id=?', (time.time(), self.fp, self.key))
            worker_status.record(c, self.key, dict(REPORT), time.time())
        self.info = dict(client='aihub-1.0.0')
        self.addCleanup(self.clear)

    def clear(self):
        with store.connect() as c:
            c.execute('DELETE FROM tasks WHERE target=?', (self.key,))
            c.execute('DELETE FROM worker_autodeploy WHERE device=?', (self.key,))
            c.execute('DELETE FROM worker_status WHERE device=?', (self.key,))
            c.execute("DELETE FROM meta WHERE key=?", (wd.STACK_META,))

    def queued(self):
        with store.connect() as c:
            return [dict(r) for r in c.execute("SELECT kind,status,created_by FROM tasks WHERE target=? AND kind='update'", (self.key,))]

    def test_an_older_worker_client_gets_the_update_queued_once(self):
        self.assertEqual(store.worker_after_checkin(self.key, self.info), 'queued')
        self.assertEqual(self.queued(), [dict(kind='update', status='pending', created_by=wd.STACK_UPDATE_BY)])
        self.assertEqual(store.worker_after_checkin(self.key, self.info), 'already queued')
        with store.connect() as c: c.execute('DELETE FROM tasks WHERE target=?', (self.key,))
        self.assertEqual(store.worker_after_checkin(self.key, self.info), 'waiting')   # once an hour at most
        with store.connect() as c: c.execute('UPDATE worker_autodeploy SET at=at-? WHERE device=?', (wd.STACK_RETRY_SECONDS + 5, self.key))
        self.assertEqual(store.worker_after_checkin(self.key, self.info), 'queued')

    def test_current_pinned_off_and_non_workers_are_left_alone(self):
        self.assertEqual(store.worker_after_checkin(self.key, dict(client=clients.client_version())), 'current')
        self.assertEqual(store.worker_after_checkin(self.key, dict(self.info, client_pin=True)), 'pinned')
        store.worker_updates_set(False)
        self.assertEqual(store.worker_after_checkin(self.key, self.info), 'off')
        self.assertFalse(store.worker_stack_files(self.key)['auto'])
        store.worker_updates_set(True)
        with store.connect() as c:
            worker_status.record(c, self.key, dict(REPORT, opencode_stack=False), time.time() + 1)
        self.assertEqual(store.worker_after_checkin(self.key, self.info), 'not a worker')
        other = store.tokens_create('Not enrolled ' + tag())['id']
        self.assertEqual(store.worker_after_checkin(other, self.info), 'not eligible')
        self.assertEqual(store.worker_after_checkin('web', self.info), 'no device')
        self.assertEqual(store.worker_after_checkin(self.key, 'nonsense'), 'no device')
        self.assertEqual(self.queued(), [])

    def test_never_while_board_work_runs_on_that_computer(self):
        twin = store.tokens_create('Same computer ' + tag())['id']
        with store.connect() as c: c.execute('UPDATE tokens SET fingerprint=? WHERE id=?', (self.fp, twin))
        h = store.prompt_handoff_create('web', 'Board work', twin)
        store.prompt_handoff_claim(twin, h['id'])
        self.assertEqual(store.worker_after_checkin(self.key, self.info), 'busy')
        store.prompt_handoff_reply(twin, h['id'], 'done')
        self.assertEqual(store.worker_after_checkin(self.key, self.info), 'queued')

    def test_the_report_carries_the_stack_and_the_panel_shows_it(self):
        stack = dict(state='updated', version='abc123def456', at=int(time.time()), note='Rebuilt the worker image.\n\n', image='rebuilt')
        store.prompt_handoffs_poll(self.key, capabilities=dict(REPORT, stack=dict(stack, secret='x' * 50, state='updated')))
        with store.connect() as c:
            raw = json.loads(c.execute('SELECT report FROM worker_status WHERE device=?', (self.key,)).fetchone()[0])
        self.assertEqual(raw['stack']['note'], 'Rebuilt the worker image.'); self.assertNotIn('secret', raw['stack'])
        store.prompt_handoffs_poll(self.key, capabilities=dict(REPORT, stack=dict(stack, state='hacked', version='../x')))
        with store.connect() as c:
            raw = json.loads(c.execute('SELECT report FROM worker_status WHERE device=?', (self.key,)).fetchone()[0])
        self.assertNotIn('stack', raw)
        store.prompt_handoffs_poll(self.key, capabilities=dict(REPORT, stack=stack))
        view = store.worker_updates_get()
        self.assertTrue(view['on']); self.assertEqual(view['client'], clients.client_version())
        mine = [w for w in view['workers'] if w['stack'].get('version') == 'abc123def456']
        self.assertEqual(len(mine), 1); self.assertFalse(mine[0]['stack_current'])
        self.assertNotIn(self.key, json.dumps(view))
        with self.assertRaises(ValueError): store.worker_updates_set('yes')


class OpenCodeConfigTestTests(unittest.TestCase):
    """The test before use: schema, models, internet allow list and a live try of each remote MCP server with its key files."""
    def setUp(self):
        single()
        with store.connect() as c:
            for t in ('opencode_configs', 'opencode_config_active', 'opencode_keys', 'opencode_key_pins', 'opencode_key_uses',
                      'opencode_setup_runs', 'opencode_config_tests', 'opencode_key_tests'):
                c.execute(f'DELETE FROM {t}')
        self.tries = []
        self.answer = (200, '')
        def fake(url, headers):
            self.tries.append((url, dict(headers)))
            return self.answer
        patcher = mock.patch.object(store, 'mcp_try', fake)
        patcher.start(); self.addCleanup(patcher.stop)

    def remote(self, url='https://mcp.example.com/mcp', key='EXAMPLE_TOKEN'):
        return json.dumps({'mcp': {'ex': {'type': 'remote', 'url': url,
                                          'headers': {'Authorization': 'Bearer {file:/run/aihub-keys/' + key + '}'}}}})

    def test_schema_and_model_problems_are_found_without_network(self):
        bad = store.opencode_config_test(text='{"mcp":{"x":{"type":"remote"}},"agent":{"a":{"model":"nobody/none"}}}')
        self.assertFalse(bad['ok'])
        self.assertTrue(any('url' in p for p in bad['problems']))
        self.assertTrue(any('nobody' in p for p in bad['problems']))
        self.assertEqual(self.tries, [])
        self.assertTrue(store.opencode_config_test(text='{"instructions":["Run the tests."]}')['ok'])
        self.assertIn('vibe/glm-5.3', oct.worker_models())

    def test_a_server_is_tried_with_its_key_and_the_key_never_comes_back(self):
        store.opencode_key_put('EXAMPLE_TOKEN', 'tok-' + 'z' * 30)
        out = store.opencode_config_test(text=self.remote())
        self.assertTrue(out['ok'], out)
        self.assertEqual(self.tries[0][1]['Authorization'], 'Bearer tok-' + 'z' * 30)
        self.assertNotIn('tok-' + 'z' * 30, json.dumps(out))
        self.answer = (401, '')
        out = store.opencode_config_test(text=self.remote())
        self.assertFalse(out['ok']); self.assertTrue(any('EXAMPLE_TOKEN' in p for p in out['problems']))
        self.answer = (None, 'timed out')
        self.assertFalse(store.opencode_config_test(text=self.remote())['ok'])

    def test_a_missing_key_is_a_warning_and_the_server_is_not_tried(self):
        out = store.opencode_config_test(text=self.remote(key='NOT_THERE'))
        self.assertTrue(out['ok']); self.assertEqual(self.tries, [])
        self.assertTrue(any('NOT_THERE' in w for w in out['warnings']))

    def test_a_failing_config_stays_a_draft_and_the_passing_one_stays_in_use(self):
        good = store.opencode_config_save('{"instructions":["one"]}')
        self.assertEqual(good['active'], 1)
        store.opencode_key_put('EXAMPLE_TOKEN', 'tok-' + 'y' * 30)
        self.answer = (404, '')
        bad = store.opencode_config_save(self.remote(), use=True)
        self.assertEqual(bad['active'], 1); self.assertFalse(bad['used']); self.assertFalse(bad['test']['ok'])
        self.assertEqual(bad['versions'][0]['test']['ok'], False)
        with self.assertRaisesRegex(ValueError, 'failed its test'): store.opencode_config_use(2)
        self.assertEqual(store.opencode_config_get()['active'], 1)
        self.answer = (200, '')
        self.assertEqual(store.opencode_config_use(2)['active'], 2)   # tested again when put in use: now it passes

    def test_a_new_key_version_that_fails_is_not_used(self):
        store.opencode_key_put('EXAMPLE_TOKEN', 'tok-' + 'a' * 30)
        store.opencode_config_save(self.remote())
        self.answer = (401, '')
        out = store.opencode_key_put('EXAMPLE_TOKEN', 'tok-' + 'b' * 30)
        self.assertEqual(out['version'], 2); self.assertFalse(out['test']['ok'])
        with store.connect() as c:
            self.assertEqual(oc.key_version_for(c, oc.OWNER, 'EXAMPLE_TOKEN')['version'], 1)   # the one that worked stays in use
        self.assertNotIn('tok-', json.dumps(out))

    def test_only_https_on_the_public_internet_is_tried(self):
        out = store.opencode_config_test(text=self.remote(url='http://mcp.example.com/mcp'))
        self.assertFalse(out['ok']); self.assertEqual(self.tries, [])
        self.assertFalse(oct._public('localhost'))
