"""Codex and Claude Code in the OpenCode worker on the account's plan (client aihub-1.67.0, hub 1.137.0)."""
import contextlib
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import MagicMock, patch

from aihubclient import project_worker as pw, tasks, worker_plans as wp

AUTH = json.dumps({'auth_mode': 'chatgpt', 'tokens': {'id_token': 'synthetic-id-token-0123456789',
                                                      'access_token': 'synthetic-access-token-0123456789',
                                                      'refresh_token': 'synthetic-refresh-token-0123456789',
                                                      'account_id': 'acct'}, 'last_refresh': '2026-12-16T00:00:00Z'}, indent=2)
RENEWED = json.dumps({'auth_mode': 'chatgpt', 'tokens': {'id_token': 'synthetic-id-token-0123456789',
                                                         'access_token': 'synthetic-access-token-renewed-99',
                                                         'refresh_token': 'synthetic-refresh-token-renewed-99',
                                                         'account_id': 'acct'}, 'last_refresh': '2026-12-17T00:00:00Z'})
TOKEN = 'sk-ant-oat01-' + 'x' * 60


def stack_files(root):
    (root/'compose.yaml').write_text('REQUEST_LIMIT EGRESS_HOSTS PLAN_HOME_DIR')
    (root/'gateway.py').write_text('REQUEST_LIMIT EGRESS_HOSTS serve_plan')
    (root/'start.mjs').write_text('const PLAN_MODELS = []')


class ModelTests(unittest.TestCase):
    def test_plan_models_are_accepted(self):
        for m in pw.PLAN_MODELS:
            self.assertEqual(pw.model_for({'model': m}, {}), m)
        self.assertEqual(wp.engine_of('codex/default'), 'codex')
        self.assertEqual(wp.engine_of('claude/opus'), 'claude')
        self.assertIsNone(wp.engine_of('vibe/glm-5.3'))
        self.assertIsNone(wp.engine_of('codex'))

    def test_plan_model_as_medium(self):
        task = dict(worker_tier='medium', environment=dict(medium='claude/sonnet'))
        self.assertEqual(pw.model_for(task, {}), 'claude/sonnet')
        with tempfile.TemporaryDirectory() as tmp:
            key = Path(tmp)/'deeprelay'
            key.write_text('k')
            low = dict(environment=dict(medium='claude/sonnet'))
            with patch.dict(os.environ, DEEPRELAY_KEY_FILE=str(key)):
                self.assertEqual(pw.model_for(low, {}), pw.LOW)   # DeepSeek key here: the low tier stays on DeepSeek
            with patch.dict(os.environ, DEEPRELAY_KEY_FILE=''):
                self.assertEqual(pw.model_for(low, {}), 'claude/sonnet')   # none: the plan model does the low tier too

    def test_commands(self):
        w = MagicMock(model='codex/default', plan=MagicMock(engine='codex'))
        cmd, pick = wp.command(w)
        self.assertIn('codex exec --skip-git-repo-check --dangerously-bypass-approvals-and-sandbox "$1"', cmd)
        self.assertIn('CODEX_HOME=/task/plan-home', cmd)
        w = MagicMock(model='codex/gpt-5.5', plan=MagicMock(engine='codex'))
        self.assertIn('--model "$2"', wp.command(w)[0])
        self.assertEqual(wp.command(w)[1], 'gpt-5.5')
        w = MagicMock(model='claude/opus', plan=MagicMock(engine='claude'), contained=False)
        cmd, pick = wp.command(w)
        self.assertIn('claude -p "$1" --model "$2" --dangerously-skip-permissions', cmd)
        self.assertEqual(pick, 'opus')

    def test_secrets_of_auth_json_lists_each_token(self):
        values = wp.secrets_of('CODEX_AUTH_JSON', AUTH)
        self.assertIn('synthetic-refresh-token-0123456789', values)
        self.assertIn('synthetic-access-token-0123456789', values)
        self.assertNotIn('acct', values)


class PrepareTests(unittest.TestCase):
    def hub(self, answers):
        hub = MagicMock()
        calls = []
        def api(op, **kw):
            calls.append((op, kw))
            got = answers[op]
            return got.pop(0) if isinstance(got, list) else got
        hub.api.side_effect = api
        hub.calls = calls
        return hub

    def test_codex_plan_from_the_hub_goes_back_renewed(self):
        hub = self.hub({'plan_signin_fetch': dict(engine='codex', kind='plan', name='CODEX_AUTH_JSON', version=3, value=AUTH),
                        'plan_signin_return': dict(saved=4)})
        with tempfile.TemporaryDirectory() as tmp:
            with contextlib.ExitStack() as stack:
                plan = wp.prepare(hub, dict(id='h1', model='codex/default', project='p'), tmp, stack)
                self.assertEqual(plan.kind, 'plan')
                self.assertEqual(json.loads((plan.home/'auth.json').read_text()), json.loads(AUTH))
                self.assertEqual((plan.home/'auth.json').stat().st_mode & 0o777, 0o600)
                self.assertIn('cli_auth_credentials_store = "file"', (plan.home/'config.toml').read_text())
                self.assertIn('chatgpt.com', plan.hosts)
                (plan.home/'auth.json').write_text(RENEWED)   # Codex renewed it while it worked
            op, kw = hub.calls[-1]
            self.assertEqual(op, 'plan_signin_return')
            self.assertEqual(json.loads(kw['value']), json.loads(RENEWED))

    def test_unchanged_sign_in_only_ends_the_hold(self):
        hub = self.hub({'plan_signin_fetch': dict(engine='codex', kind='plan', name='CODEX_AUTH_JSON', version=3, value=AUTH),
                        'plan_signin_return': dict(saved=0)})
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            wp.prepare(hub, dict(id='h1', model='codex/default', project='p'), tmp, stack)
        self.assertEqual(hub.calls[-1], ('plan_signin_return', dict(handoff_id='h1', engine='codex', value='')))

    def test_waits_while_another_task_holds_it(self):
        hub = self.hub({'plan_signin_fetch': [dict(engine='codex', busy=True, until=1), dict(engine='codex', kind='plan',
                        name='CODEX_AUTH_JSON', version=3, value=AUTH)], 'plan_signin_return': dict(saved=0)})
        checks = []
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack, patch.object(wp, 'POLL', 0):
            wp.prepare(hub, dict(id='h1', model='codex/default', project='p'), tmp, stack, lambda: checks.append(1))
        self.assertEqual(checks, [1])

    def test_gives_up_after_waiting(self):
        hub = self.hub({'plan_signin_fetch': dict(engine='codex', busy=True, until=1)})
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack, \
                patch.object(wp, 'POLL', 0), patch.object(wp, 'WAIT', -1):
            with self.assertRaisesRegex(RuntimeError, 'in use by another board task'):
                wp.prepare(hub, dict(id='h1', model='codex/default', project='p'), tmp, stack)

    def test_claude_token_and_api_key_fallback(self):
        hub = self.hub({'plan_signin_fetch': dict(engine='claude', kind='plan', name='CLAUDE_CODE_OAUTH_TOKEN', version=1, value=TOKEN)})
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            plan = wp.prepare(hub, dict(id='h1', model='claude/sonnet', project='p'), tmp, stack)
            self.assertEqual((plan.home/'.oauth-token').read_text(), TOKEN)
            self.assertFalse((plan.home/'.api-key').exists())
        hub = self.hub({'plan_signin_fetch': dict(engine='claude', kind='api_key', name='ANTHROPIC_API_KEY', version=1, value='sk-ant-api-x')})
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            plan = wp.prepare(hub, dict(id='h1', model='claude/sonnet', project='p'), tmp, stack)
            self.assertEqual(plan.kind, 'api_key')
            self.assertEqual((plan.home/'.api-key').read_text(), 'sk-ant-api-x')

    def test_older_hub_uses_this_computers_store_and_keeps_the_renewal(self):
        hub = MagicMock()
        hub.api.side_effect = RuntimeError('Unknown operation plan_signin_fetch')
        entry = dict(source='stored', projects=['p'], agents=[])
        store = {'CODEX_AUTH_JSON': AUTH}
        kept = {}
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
            hub.CONFIG = Path(tmp)/'config.json'
            st.enter_context(patch.object(wp.secrets_local, 'load', return_value={'names': {'CODEX_AUTH_JSON': entry}}))
            st.enter_context(patch.object(wp.secrets_local, 'value_of', side_effect=lambda h, n, e: store.get(n)))
            st.enter_context(patch.object(wp.secrets_local, 'set_secret', side_effect=lambda h, n, v, **kw: kept.update({n: (v, kw)})))
            with contextlib.ExitStack() as stack:
                plan = wp.prepare(hub, dict(id='h1', model='codex/default', project='p'), Path(tmp)/'.', stack)
                (plan.home/'auth.json').write_text(RENEWED)
        self.assertEqual(json.loads(kept['CODEX_AUTH_JSON'][0]), json.loads(RENEWED))
        self.assertEqual(kept['CODEX_AUTH_JSON'][1]['source'], 'stored')
        self.assertEqual(kept['CODEX_AUTH_JSON'][1]['projects'], ['p'])

    def test_no_sign_in_anywhere_says_what_to_add(self):
        hub = MagicMock()
        hub.api.return_value = dict(engine='claude', missing=['CLAUDE_CODE_OAUTH_TOKEN', 'ANTHROPIC_API_KEY'])
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack, \
                patch.object(wp.secrets_local, 'load', return_value={'names': {}}):
            with self.assertRaisesRegex(RuntimeError, 'CLAUDE_CODE_OAUTH_TOKEN'):
                wp.prepare(hub, dict(id='h1', model='claude/sonnet', project='p'), tmp, stack)

    def test_an_api_key_auth_json_is_refused(self):
        hub = self.hub({'plan_signin_fetch': dict(engine='codex', kind='plan', name='CODEX_AUTH_JSON', version=1,
                                                  value=json.dumps({'OPENAI_API_KEY': 'sk-x'}))})
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            with self.assertRaisesRegex(RuntimeError, 'not the auth.json'):
                wp.prepare(hub, dict(id='h1', model='codex/default', project='p'), tmp, stack)


class ReadinessTests(unittest.TestCase):
    def test_plan_image_alone_makes_the_computer_ready(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
            root = Path(tmp).resolve()
            stack_files(root)
            st.enter_context(patch.dict(os.environ, VIBE_KEY_FILE='', DEEPRELAY_KEY_FILE=''))
            st.enter_context(patch.object(pw.dev, 'docker_cli', return_value='docker'))
            st.enter_context(patch.object(pw.dev, 'docker', return_value=''))
            from aihubclient import worker_images
            worker_images.forget()
            st.enter_context(patch.object(pw.dev, 'inspect_images', return_value=[   # aihub-1.71.0: one image read
                dict(Id='w', RepoTags=[worker_images.WORKER], Config=dict(Labels={wp.LABEL: 'codex,claude'})),
                dict(Id='p', RepoTags=['python:3.12-slim-bookworm'], Config={})]))
            result = pw.readiness(dict(ready=True, profiles=['base']), str(root))
            self.assertTrue(result['ready'])
            self.assertEqual(result['models'], list(pw.PLAN_MODELS))

    def test_older_image_and_no_keys_is_not_ready(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
            root = Path(tmp).resolve()
            stack_files(root)
            st.enter_context(patch.dict(os.environ, VIBE_KEY_FILE='', DEEPRELAY_KEY_FILE=''))
            st.enter_context(patch.object(pw.dev, 'docker_cli', return_value='docker'))
            st.enter_context(patch.object(pw.dev, 'docker', return_value=''))
            from aihubclient import worker_images
            worker_images.forget()
            st.enter_context(patch.object(pw.dev, 'inspect_images', return_value=[
                dict(Id='w', RepoTags=[worker_images.WORKER], Config={}),
                dict(Id='p', RepoTags=['python:3.12-slim-bookworm'], Config={})]))
            self.assertFalse(pw.readiness(dict(ready=True, profiles=['base']), str(root))['ready'])


class RunTests(unittest.TestCase):
    def test_a_codex_attempt(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
            root = Path(tmp).resolve()
            stack_files(root)
            hub = MagicMock(CONFIG=root/'config.json')
            hub.secrets_in.return_value = set()
            answers = {'plan_signin_fetch': dict(engine='codex', kind='plan', name='CODEX_AUTH_JSON', version=3, value=AUTH),
                       'plan_signin_return': dict(saved=4)}
            sent = []
            def api(op, **kw):
                sent.append((op, kw))
                return answers[op]
            hub.api.side_effect = api
            st.enter_context(patch.dict(os.environ, DEEPRELAY_KEY_FILE='', VIBE_KEY_FILE=''))
            st.enter_context(patch.object(pw.dev, 'check', return_value=('docker', 'linux')))
            st.enter_context(patch.object(pw.dev, 'docker', return_value='build gateway opencode'))
            st.enter_context(patch.object(pw.worker_skills, 'refresh', return_value=None))
            work = st.enter_context(patch.object(pw.dev, 'workspace'))
            work.return_value.__enter__.return_value = dict(deadline=time.monotonic()+120, revision=8, folder='src', name='build')
            seen = {}
            def invoke(args, cwd, minutes, env):
                self.assertNotIn('synthetic-refresh-token', str(args))
                if 'exec' in args:
                    seen.update(env=dict(env), args=list(args))
                    home = Path(env['PLAN_HOME_DIR'])
                    (home/'auth.json').write_text(RENEWED)
                    (Path(env['OUTPUT_DIR'])/'report.txt').write_text('tests passed')
                    (Path(env['OUTPUT_DIR'])/'hub-changes.patch').write_text('change')
                    return 0, 'done; token synthetic-access-token-0123456789', ''
                return 0, '', ''
            st.enter_context(patch.object(tasks, 'run_agent', side_effect=invoke))
            st.enter_context(patch.object(tasks, '_hub_save', return_value=' saved'))
            task = dict(id='a123', prompt='do it', agent='opencode', project='p', model='codex/default', from_device='web',
                        environment={'active': True})
            result = tasks.execute(hub, task, dict(opencode_stack=str(root)), MagicMock())
            env = seen['env']
            self.assertEqual(env['PLAN_HOME_DIR'] and env['PLAN_HOME_MODE'], 'rw')
            self.assertIn('chatgpt.com', env['EGRESS_HOSTS'].split(','))
            self.assertEqual(env['WORKER_PROXY'], 'http://gateway:3128')
            self.assertEqual(env['WORKER_MODEL'], 'codex/default')
            self.assertEqual(Path(env['PROVIDER_FILE']).read_text() if Path(env['PROVIDER_FILE']).exists() else 'none', 'none')
            self.assertIn('codex exec', ' '.join(seen['args']))
            self.assertNotIn('synthetic-access-token-0123456789', result)
            self.assertTrue(result.startswith('OpenCode codex/default | source revision 8'))
            self.assertEqual(sent[-1][0], 'plan_signin_return')
            self.assertEqual(json.loads(sent[-1][1]['value']), json.loads(RENEWED))
            self.assertFalse(list(root.rglob('auth.json')))

    def attempt(self, model, answers, run, live=False):
        """One attempt of a plan model with stand-ins for Docker; run(args, env) is the agent. Returns (its answer or error, what the hub was told, what was shown)."""
        from aihubclient import task_live
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as st:
            root = Path(tmp).resolve(); stack_files(root); hub = MagicMock(CONFIG=root/'config.json'); hub.secrets_in.return_value = set(); sent = []
            def api(op, **kw):
                sent.append((op, kw)); return answers.get(op, {})
            hub.api.side_effect = api; hub.secret_scrub.side_effect = lambda text, values: text
            st.enter_context(patch.dict(os.environ, DEEPRELAY_KEY_FILE='', VIBE_KEY_FILE='')); st.enter_context(patch.object(wp, '_over', set()))
            st.enter_context(patch.object(pw.dev, 'check', return_value=('docker', 'linux'))); st.enter_context(patch.object(pw.dev, 'docker', return_value='build gateway opencode'))
            st.enter_context(patch.object(pw.worker_skills, 'refresh', return_value=None)); st.enter_context(patch.object(pw, '_out', {}))
            st.enter_context(patch.object(pw.dev, 'workspace')).return_value.__enter__.return_value = dict(deadline=time.monotonic()+120, revision=8, folder='src', name='build')
            shown = []
            def invoke(args, cwd, minutes, env):
                return run(args, env) if 'exec' in args else (0, '', '')
            def watched(argv_for, cwd, minutes, env, live_, controls=None, stream=None):
                args = argv_for(None, ''); code, out, err = run(args, env)
                if not stream:
                    return code, out, err
                r = stream.new(live_); shown.extend(r.line(x) for x in out.splitlines(True)); return code, r.text(), err
            st.enter_context(patch.object(tasks, 'run_agent', side_effect=invoke)); st.enter_context(patch.object(task_live, 'run', side_effect=watched)); st.enter_context(patch.object(tasks, '_hub_save', return_value=''))
            task = dict(id='a124', prompt='do it', agent='opencode', project='p', model=model, from_device='web', environment={'active': True})
            with task_live.watch(hub, task) if live else contextlib.nullcontext():
                try:
                    got = tasks.execute(hub, task, dict(opencode_stack=str(root)), MagicMock())
                except RuntimeError as e:
                    got = e
            return got, sent, ''.join(shown)

    def test_a_sign_in_that_is_over_is_told_to_the_hub(self):   # aihub-1.102.0
        answers = {'plan_signin_fetch': dict(engine='codex', kind='plan', name='CODEX_AUTH_JSON', version=3, value=AUTH), 'plan_signin_failed': dict(ended=True)}
        got, sent, _ = self.attempt('codex/default', answers, lambda args, env: (1, '', 'Your access token could not be refreshed because your refresh token was revoked. Please log out and sign in again.'))
        self.assertEqual(getattr(got, 'provider_problem', ''), 'plan sign-in ended')
        self.assertIn(('plan_signin_failed', dict(handoff_id='a124', engine='codex', version=3)), sent)
        self.assertEqual(sent[-1][0], 'plan_signin_return')   # and its hold ends as ever

    def test_a_watched_claude_shows_what_it_does(self):   # aihub-1.102.0
        lines = [dict(type='system', subtype='init', cwd='/task/source'), dict(type='assistant', message={'content': [{'type': 'tool_use', 'name': 'Read', 'input': {'file_path': '/task/source/a.py'}}]}),
                 dict(type='result', subtype='success', result='Looked at it.')]
        def agent(args, env):
            self.assertIn('stream-json', ' '.join(args)); return 0, '\n'.join(map(json.dumps, lines)) + '\n', ''
        got, _, shown = self.attempt('claude/opus', {'plan_signin_fetch': dict(engine='claude', kind='plan', name='CLAUDE_CODE_OAUTH_TOKEN', version=1, value=TOKEN)}, agent, live=True)
        self.assertEqual(got, 'OpenCode claude/opus | source revision 8\nLooked at it.'); self.assertEqual(shown, 'Reads a.py\nLooked at it.\n')


if __name__ == '__main__':
    unittest.main()
