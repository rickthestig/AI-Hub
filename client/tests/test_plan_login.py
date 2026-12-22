"""A Codex sign-in of the worker's own by device code (client aihub-1.70.0, hub 1.140.0; aihubclient/plan_login.py)."""
import io
import json
import unittest
from unittest.mock import patch

from aihubclient import plan_login as pl

AUTH = json.dumps({'auth_mode': 'chatgpt', 'tokens': {'access_token': 'synthetic-access-0123456789',   # aihub:allow-secret (made up for the test)
                                                      'refresh_token': 'synthetic-refresh-0123456789'}})   # aihub:allow-secret
OUT = ('Welcome to Codex\n\x1b[1mFollow these steps to sign in with ChatGPT using device code authorization:\x1b[0m\n'
       '1. Open this link in your browser and sign in to your account\n   \x1b[94mhttps://auth.openai.com/codex/device\x1b[0m\n'
       '2. Enter this one-time code (expires in 15 minutes)\n   \x1b[94mABCD-12345\x1b[0m\n')


class FakeProc:
    def __init__(self, text, code=0):
        self.stdout = io.StringIO(text); self.code = code; self.killed = False
    def poll(self):
        return None if self.stdout.tell() < len(self.stdout.getvalue()) else self.code
    def wait(self):
        return self.code
    def kill(self):
        self.killed = True


class FakeHub:
    def __init__(self, cancel=False):
        self.calls = []; self.cancel = cancel
    def api(self, op, **kw):
        self.calls.append((op, kw))
        if kw['state'] == 'waiting':
            return dict(state='cancelled', cancelled=True) if self.cancel else dict(state='waiting')
        if kw['state'] == 'done':
            return dict(saved=3)
        return dict(state=kw['state'])


def docker_plan(name, log=print):
    return ['docker', 'run'], None, None, ('docker', 'aihub-plan-login-x')


class PlanLoginTests(unittest.TestCase):
    def test_parse_link_and_code(self):
        self.assertEqual(pl.parse(OUT.splitlines(True)), ('https://auth.openai.com/codex/device', 'ABCD-12345'))
        self.assertEqual(pl.parse(['nothing here\n']), (None, None))
        self.assertEqual(pl.parse(['https://evil.example/x ABCD-1234\n']), (None, None))

    def test_auth_ok(self):
        self.assertTrue(pl.auth_ok(AUTH))
        self.assertFalse(pl.auth_ok('{"tokens":{}}')); self.assertFalse(pl.auth_ok('nope')); self.assertFalse(pl.auth_ok('[1]'))

    def test_signs_in_and_sends_the_file_but_never_shows_it(self):
        hub, shown = FakeHub(), []
        with patch.object(pl, 'plan', docker_plan), patch.object(pl.dev, 'docker', lambda *a, **k: ''):
            out = pl.run(hub, 'psl_0123456789abcdef', show=lambda u, c: shown.append((u, c)), log=lambda m: None,
                         runner=lambda *a, **k: FakeProc(OUT + '\n' + pl.MARK + '\n' + AUTH))
        self.assertEqual(out, dict(saved=3))
        self.assertEqual(shown, [('https://auth.openai.com/codex/device', 'ABCD-12345')])
        states = [kw['state'] for _, kw in hub.calls]
        self.assertEqual(states, ['waiting', 'done'])
        self.assertEqual(json.loads(hub.calls[-1][1]['value']), json.loads(AUTH))

    def test_failure_is_reported_with_codex_words(self):
        hub = FakeHub()
        with patch.object(pl, 'plan', docker_plan), patch.object(pl.dev, 'docker', lambda *a, **k: ''):
            with self.assertRaisesRegex(RuntimeError, 'Settings, Security'):
                pl.run(hub, 'psl_0123456789abcdef', show=lambda u, c: None, log=lambda m: None,
                       runner=lambda *a, **k: FakeProc('Error: device code login is not enabled for this account\n', code=1))
        self.assertEqual(hub.calls[-1][1]['state'], 'failed')
        self.assertNotIn('refresh', hub.calls[-1][1]['message'])

    def test_cancelled_in_the_portal_stops_codex(self):
        hub, removed = FakeHub(cancel=True), []
        proc = FakeProc(OUT)
        proc.poll = lambda: None
        with patch.object(pl, 'plan', docker_plan), patch.object(pl.dev, 'docker', lambda *a, **k: removed.append(a)):
            out = pl.run(hub, 'psl_0123456789abcdef', show=lambda u, c: None, log=lambda m: None, runner=lambda *a, **k: proc)
        self.assertEqual(out, dict(state='cancelled'))
        self.assertTrue(proc.killed); self.assertEqual(removed, [('docker', 'rm', '-f', 'aihub-plan-login-x')])

    def test_receiver_task_starts_a_process(self):
        class Hub:
            spawned = []
            def receiver_argv(self, *a): return list(a)
            def receiver_spawn(self, argv): self.spawned.append(argv)
        h = Hub()
        self.assertEqual(pl.task(h, dict(name='psl_0123456789abcdef'), {})[0], 'done')
        self.assertEqual(h.spawned, [['plan-login', 'codex', '--login', 'psl_0123456789abcdef']])
        self.assertEqual(pl.task(h, dict(name='psl_0123456789abcdef'), {'remote_plan_login': False})[0], 'skipped')
        self.assertEqual(pl.task(h, dict(name='; rm -rf /'), {})[0], 'skipped')


if __name__ == '__main__':
    unittest.main()
