"""Providers from the hub's list in the OpenCode worker (client aihub-1.89.0, hub 1.216.0): what the hub sends is checked again here, a
listed model is chosen and falls back like any other, its key file reaches only the gateway, and the four built-in providers run as before.
No provider, credential or Docker is used."""
import contextlib
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import project_worker as pw, tasks, worker_providers as wpr

BIG, SMALL = 'acme/big-model', 'acme/vendor-small-7b'
ACME = dict(id='acme', name='Acme AI', kind='openai', base_url='https://api.acme.example/v1', allow_local=False, key='ACME_API_KEY',
            models=[dict(id=BIG, name='Big', upstream='big-model', context=64000, output=4000),
                    dict(id=SMALL, name='Small', upstream='vendor/small:7b')])
KEY = 'synthetic-provider-key-0123456789'


def env(**more):
    return dict(dict(active=True, request_limit=7, providers=[ACME]), **more)


def new_stack(root):
    (root/'compose.yaml').write_text('REQUEST_LIMIT ' + wpr.ENV_URL)
    (root/'gateway.py').write_text('REQUEST_LIMIT PROVIDER_BASE_URL')
    (root/'start.mjs').write_text('UPSTREAM_MODEL')


class ListedTests(unittest.TestCase):
    def test_a_listed_provider_is_read_with_its_models_and_limits(self):
        got = wpr.listed(dict(environment=env()))
        self.assertEqual(sorted(got), [BIG, SMALL])
        self.assertEqual(got[BIG], dict(provider='acme', name='Big', base_url='https://api.acme.example/v1', allow_local=False,
                                       key='ACME_API_KEY', upstream='big-model', context=64000, output=4000))
        self.assertEqual((got[SMALL]['upstream'], got[SMALL]['context'], got[SMALL]['output']), ('vendor/small:7b', 128000, 8192))
        self.assertEqual(wpr.spec_for(dict(environment=env()), BIG)['upstream'], 'big-model')
        self.assertIsNone(wpr.spec_for(dict(environment=env()), 'acme/unknown'))
        self.assertEqual(wpr.listed({}), {})
        self.assertEqual(wpr.listed(dict(environment=dict(providers='x'))), {})

    def test_what_the_hub_sends_is_checked_again(self):
        def only(**change):
            return wpr.listed(dict(environment=env(providers=[dict(ACME, **change)])))
        for bad in (dict(id='codex'), dict(id='vibe'), dict(id='Acme'), dict(id='a/b'), dict(kind='bridge'), dict(base_url='http://api.acme.example/v1'),
                    dict(base_url='https://user:pw@api.acme.example/v1'), dict(base_url='https://api.acme.example/v1?x=1'),
                    dict(base_url='https://api.acme.example/v1#f'), dict(base_url='ftp://api.acme.example'), dict(base_url='https://'),
                    dict(base_url='https://api.acme.example/v1 x'), dict(base_url=None), dict(key='lower-case'), dict(key=7)):
            self.assertEqual(only(**bad), {}, bad)
        # plain http and a private name only when the hub says the model server is on the owner's own network
        self.assertEqual(only(base_url='http://models.lan:11434/v1', allow_local=True)[BIG]['base_url'], 'http://models.lan:11434/v1')
        self.assertEqual(only(key='')[BIG]['key'], '')   # an endpoint that needs no key
        # a model of another provider's name, a malformed id or model id is left out; the rest stay
        models = [dict(id='other/x', upstream='x'), dict(id='acme/has space', upstream='x'), dict(id='acme/ok', upstream='bad id'),
                  dict(id='acme/fine', upstream='fine', context=5, output='big'), 'text']
        got = only(models=models)
        self.assertEqual(sorted(got), ['acme/fine'])
        self.assertEqual((got['acme/fine']['context'], got['acme/fine']['output']), (128000, 8192))   # out of range: the defaults
        # a built-in model id is never a listed provider's
        self.assertIsNone(wpr.spec_for(dict(environment=env(providers=[dict(ACME, id='deeprelay')])), pw.LOW))


class ModelTests(unittest.TestCase):
    def test_a_listed_model_is_chosen_by_name_as_medium_and_as_small(self):
        self.assertEqual(pw.model_for(dict(model=BIG, environment=env()), {}), BIG)
        with self.assertRaisesRegex(RuntimeError, 'Unsupported'):
            pw.model_for(dict(model=BIG, environment=dict(active=True)), {})   # the hub did not hand that provider
        task = dict(worker_tier='medium', environment=env(medium=BIG))
        self.assertEqual(pw.model_for(task, {}), BIG)
        self.assertEqual(pw.model_for(dict(environment=env(medium=BIG)), {}), BIG)   # no small model picked: the listed medium does small tasks too
        self.assertEqual(pw.model_for(dict(environment=env(medium=BIG, low=SMALL)), {}), SMALL)
        self.assertEqual(pw.model_for(dict(worker_tier='medium', environment=env(medium=BIG, low=SMALL)), {}), BIG)
        self.assertEqual(pw.model_for(dict(environment=env(medium='claude/sonnet', low=SMALL)), {}), SMALL)
        self.assertEqual(pw.model_for(dict(environment=env(medium=BIG, low=pw.MEDIUM[1])), {}), pw.MEDIUM[1])   # a built-in small model
        with self.assertRaisesRegex(RuntimeError, 'Invalid'):
            pw.model_for(dict(environment=env(medium='acme/unknown')), {})
        with self.assertRaisesRegex(RuntimeError, 'Invalid'):
            pw.model_for(dict(environment=env(medium=['x'])), {})

    def test_the_built_in_choice_is_what_it_always_was(self):
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp)/'k'
            key.write_text('k')
            with patch.dict(os.environ, DEEPRELAY_KEY_FILE=str(key)):
                for environment in (dict(), dict(medium='receiver'), dict(medium='vibe/glm-5.3', low=''), env(medium='claude/opus', low=''),
                                    dict(medium='vibe/glm-5.3', low='acme/not-listed')):
                    self.assertEqual(pw.model_for(dict(environment=environment), {}), pw.LOW, environment)
            with patch.dict(os.environ, DEEPRELAY_KEY_FILE=''):
                self.assertEqual(pw.model_for(dict(environment=env(medium='claude/opus')), {}), 'claude/opus')
        self.assertEqual(pw.model_for(dict(worker_tier='medium', environment=env()), {}), pw.MEDIUM[0])
        self.assertEqual(pw.model_for(dict(model='glm-5.3', environment=env()), {}), pw.MEDIUM[1])

    def test_the_fallback_chain_may_hold_listed_models(self):
        plan = dict(on='provider', chains={}, steps=[[BIG], ['codex/default'], [SMALL, pw.LOW, 'other/unknown']],
                    providers={BIG: 'acme', SMALL: 'acme', 'other/unknown': 'other', pw.LOW: 'deeprelay'})
        task = dict(environment=env(fallback=plan))
        self.assertEqual(pw.fallback_models(task, 'vibe/glm-5.3'), [BIG, 'codex/default', SMALL, pw.LOW])
        self.assertEqual(pw.fallback_models(task, BIG), ['codex/default', SMALL, pw.LOW])
        providers = pw.fallback_providers(task)
        self.assertEqual((providers[BIG], providers[SMALL], providers[pw.LOW]), ('acme', 'acme', 'deeprelay'))
        self.assertNotIn('other/unknown', providers)
        # a hub that hands no listed provider: only the models this client knows, as before
        self.assertEqual(pw.fallback_models(dict(environment=dict(fallback=plan)), 'vibe/glm-5.3'), ['codex/default', pw.LOW])


class StackTests(unittest.TestCase):
    def test_older_stack_files_do_not_take_a_listed_provider(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for file in ('compose.yaml', 'gateway.py', 'start.mjs'):
                (root/file).write_text('REQUEST_LIMIT')
            self.assertFalse(wpr.stack_ready(root))
            self.assertFalse(wpr.stack_ready(root/'missing'))
            hub = MagicMock()
            with patch.object(pw.dev, 'check', return_value=('docker', 'linux')), self.assertRaises(RuntimeError) as failed:
                pw._plan(hub, dict(id='t', model=BIG, environment=env()), root, dict(opencode_stack=str(root)), None)
            self.assertEqual(failed.exception.provider_problem, 'not set up on this computer')   # so the chain goes on
            self.assertEqual(wpr.ready_models(hub, root), [])
            hub.api.assert_not_called()
            new_stack(root)
            self.assertTrue(wpr.stack_ready(root))

    def test_the_real_stack_files_take_a_listed_provider(self):
        root = Path(__file__).resolve().parents[2]/'deploy'/'opencode'
        if not root.is_dir():
            self.skipTest('deploy/opencode is not beside this client')
        self.assertTrue(wpr.stack_ready(root))
        compose = (root/'compose.yaml').read_text()
        for name in wpr.ENV_NAMES:
            self.assertIn('${' + name + ':-}', compose)


class KeyTests(unittest.TestCase):
    def test_the_key_file_comes_from_the_hub_or_this_computer_and_only_as_a_file(self):
        spec = wpr.listed(dict(environment=env()))[BIG]
        task = dict(id='h1', project='p')
        with tempfile.TemporaryDirectory() as tmp:
            hub = MagicMock()
            hub.api.return_value = dict(keys={'ACME_API_KEY': dict(version=2, value=KEY + '\n')}, missing=[])
            path, values = wpr.key_file(hub, task, spec, tmp)
            hub.api.assert_called_once_with('opencode_key_fetch', handoff_id='h1', names=['ACME_API_KEY'])
            self.assertEqual((path.read_text(), values), (KEY, [KEY]))
            if os.name != 'nt':
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        with tempfile.TemporaryDirectory() as tmp:   # not on the hub: this computer's own store, when it allows the project and OpenCode
            hub = MagicMock()
            hub.api.return_value = dict(keys={}, missing=['ACME_API_KEY'])
            with patch.object(wpr.worker_opencode_config, '_local', return_value=KEY) as local:
                path, values = wpr.key_file(hub, task, spec, tmp)
            local.assert_called_once_with(hub, 'ACME_API_KEY', 'p')
            self.assertEqual((path.read_text(), values), (KEY, [KEY]))
        with tempfile.TemporaryDirectory() as tmp:   # an older hub refuses the call: the computer's store still counts
            hub = MagicMock()
            hub.api.side_effect = RuntimeError('Unknown operation')
            with patch.object(wpr.worker_opencode_config, '_local', return_value=None):
                with self.assertRaisesRegex(RuntimeError, 'ACME_API_KEY is not on the hub or on this computer') as failed:
                    wpr.key_file(hub, task, spec, tmp)
            self.assertNotIn(KEY, str(failed.exception))
            self.assertFalse((Path(tmp)/'provider-key').exists())
        with tempfile.TemporaryDirectory() as tmp:   # an endpoint that needs no key: a placeholder, and nothing to hide
            hub = MagicMock()
            path, values = wpr.key_file(hub, task, dict(spec, key=''), tmp)
            self.assertEqual((path.read_text(), values), ('none', []))
            hub.api.assert_not_called()


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        wpr._listed.update(at=0.0, providers=[])
        self.addCleanup(lambda: wpr._listed.update(at=0.0, providers=[]))

    def test_a_computer_reports_the_listed_models_it_can_run(self):
        answer = dict(providers=[dict(id='acme', key='ACME_API_KEY', on_hub=True, models=[BIG, SMALL, 'other/x', 7]),
                                 dict(id='here', key='HERE_KEY', on_hub=False, models=['here/m']),
                                 dict(id='nokey', key='', on_hub=False, models=['nokey/m']),
                                 dict(id='gone', key='GONE_KEY', on_hub=False, models=['gone/m']),
                                 dict(id='codex', key='', models=['codex/default']), 'junk'])
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            new_stack(root)
            hub = MagicMock()
            hub.api.return_value = answer
            clock = [100.0]
            with patch.object(wpr.secrets_local, 'load', return_value=dict(names={'HERE_KEY': {}})):
                self.assertEqual(wpr.ready_models(hub, root, lambda: clock[0]), [BIG, SMALL, 'here/m', 'nokey/m'])
                clock[0] += wpr.LIST_FOR - 1
                wpr.ready_models(hub, root, lambda: clock[0])
                hub.api.assert_called_once_with('worker_provider_models')   # kept between probes
                clock[0] += 2
                hub.api.side_effect = RuntimeError('Unknown operation')   # an older hub: none
                self.assertEqual(wpr.ready_models(hub, root, lambda: clock[0]), [])

    def test_listed_models_make_a_computer_ready_without_a_built_in_key(self):
        from aihubclient import worker_images
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
            root = Path(tmp).resolve()
            new_stack(root)
            st.enter_context(patch.dict(os.environ, DEEPRELAY_KEY_FILE='', VIBE_KEY_FILE='', VIBE_BASE_URL=''))
            st.enter_context(patch.object(pw.dev, 'docker_cli', return_value='docker'))
            st.enter_context(patch.object(pw, '_compose_ok'))
            facts = {worker_images.WORKER: dict(labels={}), worker_images.GATEWAYS[0]: dict(labels={})}
            st.enter_context(patch.object(worker_images, 'images_seen', return_value=facts))
            st.enter_context(patch.object(pw.dev, 'docker', return_value=''))
            st.enter_context(patch.object(pw.worker_plans, 'stack_ready', return_value=False))
            data = dict(ready=True, reason='ready', profiles=['base'])
            self.assertFalse(pw.readiness(dict(data), root)['ready'])   # nothing it can run
            got = pw.readiness(dict(data), root, [BIG, SMALL])
            self.assertTrue(got['ready'])
            self.assertEqual(got['models'], [BIG, SMALL])


class LifecycleTests(unittest.TestCase):
    def run_task(self, task, environ, hub_keys=None):
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
            root = Path(tmp).resolve()
            builtin = root/'provider'
            builtin.write_text('synthetic-built-in-secret')
            new_stack(root)
            hub = MagicMock(CONFIG=root/'config.json')
            hub.secrets_in.return_value = set()
            def api(op, **kw):
                if op == 'opencode_key_fetch':
                    return dict(keys=hub_keys or {}, missing=[])
                raise RuntimeError('Unknown operation ' + op)
            hub.api.side_effect = api
            st.enter_context(patch.dict(os.environ, dict(environ, DEEPRELAY_KEY_FILE=str(builtin))))
            st.enter_context(patch.object(pw.dev, 'check', return_value=('docker', 'linux')))
            docker = st.enter_context(patch.object(pw.dev, 'docker'))
            docker.return_value = 'build gateway opencode'
            work = st.enter_context(patch.object(pw.dev, 'workspace'))
            work.return_value.__enter__.return_value = dict(deadline=time.monotonic()+120, revision=8, folder='src', name='build')
            seen = {}
            def invoke(args, cwd, minutes, env):
                self.assertNotIn(KEY, str(args))
                if 'exec' in args:
                    seen.update(env=dict(env), key=Path(env['PROVIDER_FILE']).read_text())
                    (Path(env['OUTPUT_DIR'])/'report.txt').write_text('tests passed with ' + KEY)
                    return 0, 'answer ' + KEY, ''
                return 0, '', ''
            st.enter_context(patch.object(tasks, 'run_agent', side_effect=invoke))
            st.enter_context(patch.object(tasks, '_hub_save', return_value=' saved'))
            result = tasks.execute(hub, task, dict(opencode_stack=str(root)), MagicMock())
            self.assertFalse(list(root.rglob('provider-key')))   # removed with the attempt's private folder
            return result, seen

    def test_a_listed_provider_runs_with_its_address_model_and_key_file(self):
        task = dict(id='a123', prompt='do it', agent='opencode', project='p', model=BIG, from_device='web', environment=env())
        environ = {'VIBE_BASE_URL': 'https://vibe.example/v1', 'DEEPRELAY_BASE_URL': 'https://relay.example/v1', wpr.ENV_URL: 'https://planted.example/v1'}
        result, seen = self.run_task(task, environ, {'ACME_API_KEY': dict(version=1, value=KEY)})
        e = seen['env']
        self.assertEqual(seen['key'], KEY)
        self.assertEqual((e['WORKER_MODEL'], e[wpr.ENV_URL], e[wpr.ENV_UPSTREAM], e[wpr.ENV_LOCAL], e[wpr.ENV_CONTEXT], e[wpr.ENV_OUTPUT]),
                         (BIG, 'https://api.acme.example/v1', 'big-model', '', '64000', '4000'))
        self.assertNotIn('VIBE_BASE_URL', e)
        self.assertNotIn('DEEPRELAY_BASE_URL', e)
        self.assertEqual(e['GATEWAY_IMAGE'], 'python:3.12-slim-bookworm')
        self.assertTrue(result.startswith('OpenCode ' + BIG + ' | source revision 8'))
        self.assertNotIn(KEY, result)   # the key's value is cut from the answer and the report

    def test_a_built_in_model_gets_nothing_of_a_listed_provider(self):
        task = dict(id='a124', prompt='do it', agent='opencode', project='p', from_device='web', environment=env())
        environ = {name: 'planted' for name in wpr.ENV_NAMES}   # set on this computer by mistake or by someone else: never passed on
        result, seen = self.run_task(task, environ)
        for name in wpr.ENV_NAMES:
            self.assertNotIn(name, seen['env'])
        self.assertEqual(seen['env']['WORKER_MODEL'], pw.LOW)
        self.assertEqual(seen['key'], 'synthetic-built-in-secret')

    def test_a_missing_key_file_lets_the_chain_go_on(self):
        task = dict(id='a125', prompt='do it', agent='opencode', project='p', model=BIG, from_device='web', environment=env())
        with patch.object(wpr.worker_opencode_config, '_local', return_value=None), self.assertRaises(RuntimeError) as failed:
            self.run_task(task, {})
        self.assertIn('ACME_API_KEY', str(failed.exception))


if __name__ == '__main__':
    unittest.main()
