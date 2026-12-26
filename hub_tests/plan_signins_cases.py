"""Plan sign-ins for Codex and Claude Code in the OpenCode worker (hub 1.137.0, client aihub-1.67.0; hubstore/plan_signins.py,
docs/plan-signins.md): the key files CODEX_AUTH_JSON and CLAUDE_CODE_OAUTH_TOKEN are checked by shape only, fetched only by the computer
holding board work, a ChatGPT sign-in is held by one task at a time and its renewal comes back as the next version."""
from hub_tests.fixtures import *  # noqa: F401,F403  (sets the temporary data folder first)
import json, shutil, subprocess, unittest
from unittest.mock import patch
from pathlib import Path
import store, server
from hubstore import plan_signins as ps, access, environments
from hubstore.policy import Forbidden
from hubweb import operations
from hub_tests.opencode_setup_cases import _Base, board_work
__all__ = ['PlanSigninShapeTests', 'PlanSigninFetchTests', 'PlanSigninFilesTests', 'PlanSigninEndedTests']
ROOT = Path(__file__).resolve().parents[1]


def auth(refresh='synthetic-refresh-token-0123456789', access_token='synthetic-access-0123456789'):
    return json.dumps({'auth_mode': 'chatgpt', 'tokens': {'id_token': 'synthetic-id-0123456789', 'access_token': access_token,
                                                          'refresh_token': refresh, 'account_id': 'acct'}}, indent=2)


TOKEN = 'sk-ant-oat01-' + 'y' * 60


def clear_holds():
    with store.connect() as c:
        c.execute('DELETE FROM plan_signin_holds')
        c.execute('DELETE FROM plan_signin_ended')


class PlanSigninShapeTests(_Base):
    def setUp(self):
        super().setUp(); clear_holds(); self.addCleanup(clear_holds)

    def test_shapes(self):
        self.assertEqual(ps.shape_problems('CODEX_AUTH_JSON', auth()), [])
        self.assertIn('not JSON', ps.shape_problems('CODEX_AUTH_JSON', 'nope')[0])
        self.assertIn('OPENAI_API_KEY instead', ps.shape_problems('CODEX_AUTH_JSON', '{"OPENAI_API_KEY":"sk-x"}')[0])
        self.assertIn('codex login', ps.shape_problems('CODEX_AUTH_JSON', '{"tokens":{}}')[0])
        self.assertEqual(ps.shape_problems('CLAUDE_CODE_OAUTH_TOKEN', TOKEN), [])
        self.assertIn('setup-token', ps.shape_problems('CLAUDE_CODE_OAUTH_TOKEN', 'sk-ant-api03-xyz')[0])

    def test_a_bad_plan_key_version_is_kept_but_not_used(self):
        store.opencode_key_put('CLAUDE_CODE_OAUTH_TOKEN', TOKEN)
        store.opencode_key_put('CLAUDE_CODE_OAUTH_TOKEN', 'not a token')
        k = store.tokens_create('plan shape ' + tag())['id']
        got = store.plan_signin_fetch(k, board_work(k), 'claude')
        self.assertEqual((got['kind'], got['version'], got['value']), ('plan', 1, TOKEN))

    def test_a_codex_version_cannot_be_pinned(self):
        store.opencode_key_put('CODEX_AUTH_JSON', auth())
        with self.assertRaisesRegex(ValueError, 'plan-signins'):
            store.opencode_key_use('CODEX_AUTH_JSON', 1)

    def test_a_worker_reports_the_models_it_can_run(self):
        from hubstore import worker_status
        import time
        k = store.tokens_create('plan report ' + tag())['id']
        try:
            store.prompt_handoffs_poll(k, capabilities=dict(ready=True, profiles=['python'], reason='ready', cpus=4, memory_mb=4096, load=1.0,
                                                            opencode_stack=True, models=['claude/opus', 'codex/default', 'evil/model', 7]))
            with store.connect() as c:
                report = worker_status.ready_reports(c, 'python', time.time())[k]
            self.assertEqual(report['models'], ['claude/opus', 'codex/default'])
        finally:
            with store.connect() as c:
                c.execute('DELETE FROM worker_status WHERE device=?', (k,))

    def test_plan_models_are_known(self):
        self.assertEqual(environments.PLAN_MODELS, ('codex/default', 'claude/sonnet', 'claude/opus'))
        for op in ('plan_signin_fetch', 'plan_signin_return'):
            self.assertIn(op, operations.DEVICE); self.assertIn(op, server.COMPUTER_ONLY); self.assertIn(op, access.READ_OPS)
            self.assertNotIn(op, operations.ADMIN)


class PlanSigninFetchTests(_Base):
    def setUp(self):
        super().setUp(); clear_holds(); self.addCleanup(clear_holds)
        self.k = store.tokens_create('plan worker ' + tag())['id']
        self.o = store.tokens_create('plan other ' + tag())['id']

    def test_plan_first_then_api_key_then_missing(self):
        hid = board_work(self.k)
        self.assertEqual(store.plan_signin_fetch(self.k, hid, 'claude')['missing'], ['CLAUDE_CODE_OAUTH_TOKEN', 'ANTHROPIC_API_KEY'])
        store.opencode_key_put('ANTHROPIC_API_KEY', 'sk-ant-api03-synthetic')
        self.assertEqual(store.plan_signin_fetch(self.k, hid, 'claude')['kind'], 'api_key')
        store.opencode_key_put('CLAUDE_CODE_OAUTH_TOKEN', TOKEN)
        got = store.plan_signin_fetch(self.k, hid, 'claude')
        self.assertEqual((got['kind'], got['name'], got['value']), ('plan', 'CLAUDE_CODE_OAUTH_TOKEN', TOKEN))
        with self.assertRaises(ValueError):
            store.plan_signin_fetch(self.k, hid, 'gemini')
        with self.assertRaises(Forbidden):
            store.plan_signin_fetch(self.o, hid, 'claude')   # not its work
        with self.assertRaises(Forbidden):
            store.plan_signin_fetch('web', hid, 'claude')
        with self.assertRaisesRegex(ValueError, 'does not renew'):
            store.plan_signin_return(self.k, hid, 'claude', '')

    def test_one_task_at_a_time_holds_the_chatgpt_sign_in_and_its_renewal_comes_back(self):
        store.opencode_key_put('CODEX_AUTH_JSON', auth())
        first, second = board_work(self.k), board_work(self.o)
        got = store.plan_signin_fetch(self.k, first, 'codex')
        self.assertEqual((got['kind'], got['version']), ('plan', 1))
        busy = store.plan_signin_fetch(self.o, second, 'codex')
        self.assertTrue(busy['busy'])
        self.assertIn('CODEX_AUTH_JSON', store.opencode_config_get()['keys'][0]['name'])
        self.assertTrue(store.opencode_config_get()['keys'][0].get('held_until'))
        with self.assertRaises(Forbidden):
            store.plan_signin_return(self.o, second, 'codex', auth('other'))   # it holds nothing
        self.assertEqual(store.plan_signin_return(self.k, first, 'codex', auth())['saved'], 0)   # unchanged: only the hold ends
        got = store.plan_signin_fetch(self.o, second, 'codex')
        self.assertEqual(got['version'], 1)
        renewed = auth('synthetic-refresh-renewed-0123456789', 'synthetic-access-renewed-0123456789')
        self.assertEqual(store.plan_signin_return(self.o, second, 'codex', renewed)['saved'], 2)
        third = board_work(self.k)
        got = store.plan_signin_fetch(self.k, third, 'codex')
        self.assertEqual((got['version'], json.loads(got['value'])), (2, json.loads(renewed)))
        with self.assertRaisesRegex(ValueError, 'nothing was saved'):
            store.plan_signin_return(self.k, third, 'codex', '{"tokens":{}}')
        with store.connect() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM plan_signin_holds').fetchone()[0], 0)   # the hold ended before the check
        self.assertNotIn('synthetic-refresh', json.dumps(store.opencode_config_get()))

    def test_a_finished_task_gives_way(self):
        store.opencode_key_put('CODEX_AUTH_JSON', auth())
        first, second = board_work(self.k), board_work(self.o)
        store.plan_signin_fetch(self.k, first, 'codex')
        store.prompt_handoff_reply(self.k, first, 'Done.')   # its claim is over, so the hold no longer stands
        self.assertEqual(store.plan_signin_fetch(self.o, second, 'codex')['kind'], 'plan')
        with self.assertRaises(Forbidden):
            store.plan_signin_return(self.k, first, 'codex', auth('late-refresh-token-0123456789'))   # a late renewal is refused


class PlanSigninFilesTests(unittest.TestCase):
    def test_the_worker_image_and_stack_carry_both_engines(self):
        stack = ROOT / 'deploy' / 'opencode'
        docker = (stack / 'Dockerfile').read_text()
        for text in ('@openai/codex@', '@anthropic-ai/claude-code@', 'aihub.worker.plans="codex,claude"', 'DISABLE_AUTOUPDATER=1'):
            self.assertIn(text, docker)
        compose = (stack / 'compose.yaml').read_text()
        self.assertIn('${PLAN_HOME_DIR:-./no-plan-home}:/task/plan-home:${PLAN_HOME_MODE:-ro}', compose)
        self.assertTrue((stack / 'no-plan-home').is_dir())
        self.assertIn('PLAN_MODELS', (stack / 'start.mjs').read_text())
        from client.aihubclient import worker_plans
        self.assertTrue(worker_plans.stack_ready(stack))
        self.assertEqual(worker_plans.PLAN_MODELS, environments.PLAN_MODELS)

    def test_the_gateway_holds_no_key_for_these_runs(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location('plan_gateway', ROOT / 'deploy' / 'opencode' / 'gateway.py')
        gw = importlib.util.module_from_spec(spec); spec.loader.exec_module(gw)
        self.assertEqual(gw.plan_engine('codex/default'), 'codex'); self.assertEqual(gw.plan_engine('claude/opus'), 'claude')
        self.assertIsNone(gw.plan_engine('vibe/glm-5.3')); self.assertIsNone(gw.plan_engine('codex'))
        self.assertEqual((gw.egress_idle('600'), gw.egress_idle('x'), gw.egress_idle('1'), gw.egress_idle('9999')), (600, 60, 15, 900))
        with self.assertRaisesRegex(ValueError, 'EGRESS_HOSTS'):
            import os
            from unittest import mock
            with mock.patch.dict(os.environ, EGRESS_HOSTS=''):
                gw.serve_plan('codex/default', 1)


class PlanSigninEndedTests(_Base):   # hub 1.323.0
    def setUp(self):
        super().setUp(); clear_holds(); self.addCleanup(clear_holds)
        self.k = store.tokens_create('ended worker ' + tag())['id']
        self.o = store.tokens_create('ended other ' + tag())['id']

    def alerts(self):
        return [a['id'] for a in store.alerts() if a['id'].startswith('plan-signin:')]

    def test_a_sign_in_that_is_over_is_said_once_and_given_to_nobody_until_there_is_a_new_one(self):
        store.opencode_key_put('CODEX_AUTH_JSON', auth()); store.opencode_key_put('OPENAI_API_KEY', 'synthetic-api-key')
        work = board_work(self.k); store.plan_signin_fetch(self.k, work, 'codex')
        self.assertEqual(self.alerts(), []); self.assertNotIn('ended', store.plan_signin_login_get())
        self.assertEqual(store.plan_signin_failed(self.k, work, 'codex', 1), dict(ended=True))
        self.assertEqual(store.plan_signin_failed(self.k, work, 'codex', 1), dict(ended=True))   # again: still one
        self.assertEqual(self.alerts(), ['plan-signin:codex'])
        self.assertEqual(store.plan_signin_login_get()['ended']['version'], 1)
        key = {k['name']: k for k in store.opencode_config_get()['keys']}['CODEX_AUTH_JSON']
        self.assertEqual((key['ended']['version'], [v['version'] for v in key['versions']]), (1, [1]))   # the key file is kept
        got = store.plan_signin_fetch(self.o, board_work(self.o), 'codex')
        self.assertEqual((got.get('ended'), got.get('value')), (True, None))   # and the API key, which costs money, is not used in its place
        store.plan_signin_return(self.k, work, 'codex', '')
        store.opencode_key_put('CODEX_AUTH_JSON', auth('a-new-refresh-token-0123456789'))
        self.assertEqual(self.alerts(), []); self.assertNotIn('ended', store.plan_signin_login_get())
        self.assertEqual(store.plan_signin_fetch(self.o, board_work(self.o), 'codex')['version'], 2)
        self.assertEqual(store.plan_signin_failed(self.k, work, 'codex', 1), dict(ended=False))   # late word of the old one
        self.assertEqual(self.alerts(), [])

    def test_only_the_computer_that_got_it_can_say_so(self):
        store.opencode_key_put('CLAUDE_CODE_OAUTH_TOKEN', TOKEN)
        work = board_work(self.k); store.plan_signin_fetch(self.k, work, 'claude')
        for key, id, version in ((self.o, work, 1), (self.k, board_work(self.k), 1), (self.k, work, 2), ('web', work, 1)):
            with self.assertRaises(Forbidden):
                store.plan_signin_failed(key, id, 'claude', version)
        for version in ('1', True, None):
            with self.assertRaises(ValueError):
                store.plan_signin_failed(self.k, work, 'claude', version)
        with self.assertRaises(ValueError):
            store.plan_signin_failed(self.k, work, 'gemini', 1)
        self.assertEqual(self.alerts(), [])
        self.assertIn('plan_signin_failed', operations.DEVICE); self.assertIn('plan_signin_failed', server.COMPUTER_ONLY); self.assertNotIn('plan_signin_failed', operations.ADMIN)

    def test_the_alert_has_words_and_a_place(self):
        from hubstore import hub_health
        from hubstore.faults import alert_cleared_words
        store.opencode_key_put('CLAUDE_CODE_OAUTH_TOKEN', TOKEN)
        work = board_work(self.k); store.plan_signin_fetch(self.k, work, 'claude'); store.plan_signin_failed(self.k, work, 'claude', 1)
        with store.connect() as c:
            [p] = [p for p in hub_health._hh_alerts(c, 0) if p['id'] == 'plan-signin:claude']
        self.assertEqual((p['title'], p['open']), ("Claude Code's sign-in for the workers has ended", '#settings/infrastructure'))
        self.assertIn('Claude Code', alert_cleared_words('plan-signin:claude'))

    @unittest.skipUnless(shutil.which('node'), 'node is not installed')
    def test_the_portal_says_it_where_the_sign_in_is_made(self):
        r = subprocess.run(['node', str(ROOT / 'portal_tests' / 'plan_signin_ended_test.js')], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_a_claim_names_the_plans_that_are_over(self):
        from hubstore import environments, prompt_handoffs
        store.opencode_key_put('CODEX_AUTH_JSON', auth())
        work = board_work(self.k); store.plan_signin_fetch(self.k, work, 'codex')
        def claimed():
            h = store.prompt_handoff_create('web', 'Do it', to=self.k, agent='opencode')
            with patch.object(prompt_handoffs, '_claim_environment', lambda *a, **k: dict(active=True)):
                return store.prompt_handoff_claim(self.k, h['id'])['environment']
        self.assertNotIn('plan_ended', claimed())
        store.plan_signin_failed(self.k, work, 'codex', 1)
        self.assertEqual(claimed()['plan_ended'], ['codex'])
