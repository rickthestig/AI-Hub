"""Client aihub-1.57.0: the small security fixes from the Dec 15 client audit. No network, no real agents, no keychain."""
import contextlib
import io
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub  # noqa: E402
import modelswitch  # noqa: E402
from aihubclient import agents, hub_patch, receiver, secrets_local, task_tools  # noqa: E402


class NoProjectHub:
    def api(self, op, **args):
        return {'project': args.get('project_id'), 'tools': [{'kind': 'command', 'name': n} for n in ('docker', 'podman', 'kubectl', 'git')]}


class HostEscapeTests(unittest.TestCase):
    def test_container_and_privilege_tools_never_become_rules(self):
        tools = [{'kind': 'command', 'name': n} for n in ('docker', 'Docker.exe', 'podman', 'kubectl', 'nsenter', 'systemd-run', 'pytest')]
        self.assertEqual(task_tools.rules(tools), ['Bash(pytest:*)'])

    def test_a_task_with_a_development_container_may_only_exec_into_it(self):
        folder, home = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
        t = {'id': 'bt_1', 'from_device': 'web', 'project': 'p'}
        with mock.patch.object(task_tools, 'access', return_value=None):
            allow = task_tools.apply(NoProjectHub(), t, folder, home=home, container='aihub-0123abcd')
            self.assertIn('Bash(docker exec aihub-0123abcd:*)', allow)
            self.assertNotIn('Bash(docker:*)', allow)
            self.assertIn('Bash(git:*)', allow)
            for bad in ('-x', 'a b', 'a;rm', ''):
                self.assertFalse([r for r in task_tools.apply(NoProjectHub(), t, folder, home=home, container=bad) if 'docker' in r])


class RedirectTests(unittest.TestCase):
    def follow(self, start, to, key=True):
        req = urllib.request.Request(start, headers={'Authorization': 'Bearer k'} if key else {})
        return aihub._KeyStaysHome().redirect_request(req, io.BytesIO(), 302, 'Found', {}, to)

    def test_the_key_goes_only_to_the_same_host(self):
        self.assertIsNotNone(self.follow('https://hub.example/ai/remote/rpc', 'https://hub.example/ai/remote/rpc2'))
        self.assertIsNotNone(self.follow('http://hub.example/x', 'https://hub.example/x'))
        for to in ('https://other.example/x', 'http://hub.example/x', 'https://hub.example:8443/x', 'https://hub.example.evil/x'):
            with self.subTest(to), self.assertRaises(urllib.error.HTTPError):
                self.follow('https://hub.example/x', to)

    def test_requests_without_the_key_redirect_as_before(self):
        self.assertIsNotNone(self.follow('https://hub.example/x', 'https://other.example/y', key=False))

    def test_the_opener_is_installed(self):   # by name: a test file beside this one may have loaded the client a second time
        self.assertTrue(any(type(h).__name__ == '_KeyStaysHome' for h in urllib.request._opener.handlers))


class ScrubTests(unittest.TestCase):
    def test_a_missing_command_still_hides_secret_values(self):
        class Hub:
            def secret_env(self, project, use):
                return {'TOKEN': 's3cret-value'}, ['s3cret-value']

            def command_list(self, commands):
                return [['echo', 's3cret-value'], ['no-such-program-aihub']]

            def secret_scrub(self, text, values):
                return secrets_local.scrub(text, values)
        ok, out = receiver.run_commands(Hub(), 'x', tempfile.mkdtemp(), project='p', use='checks')
        self.assertFalse(ok)
        self.assertIn('command not found', out)
        self.assertNotIn('s3cret-value', out)


class LineEndingTests(unittest.TestCase):
    def test_a_crlf_patch_reaches_the_hub_unchanged(self):
        folder = Path(tempfile.mkdtemp())
        patch_file = folder / 'fix.patch'
        patch_file.write_bytes(b'--- a/w.txt\r\n+++ b/w.txt\r\n@@ -1 +1 @@\r\n-old\r\n+new\r\n')
        sent = {}

        class Hub:
            def api(self, op, **args):
                if op == 'patch_files':
                    sent.update(args)
                    return {'revision': 2}
                return [{'id': 'p', 'revision': 1}]
        hub_patch.save(Hub(), 'p', patch_file, base=1)
        self.assertIn('+new\r\n', sent['edits'][0]['diff'])


class KeychainTests(unittest.TestCase):
    def test_macos_keeps_the_value_off_the_command_line(self):
        calls = []

        def run(argv, **kw):
            calls.append((argv, kw.get('input')))
            out = 'pa$$ word\n' if 'find-generic-password' in argv else ''
            return subprocess.CompletedProcess(argv, 0, out, '')
        with mock.patch.object(secrets_local.sys, 'platform', 'darwin'), mock.patch.object(secrets_local.subprocess, 'run', run):
            secrets_local._keyring_set('API_KEY', 'pa$$ word')
        self.assertTrue(all('pa$$ word' not in ' '.join(argv) for argv, _ in calls))
        self.assertIn('-X ' + 'pa$$ word'.encode().hex(), calls[0][1])

    def test_a_value_that_does_not_read_back_is_an_error(self):
        run = lambda argv, **kw: subprocess.CompletedProcess(argv, 0, 'other\n', '')  # noqa: E731
        with mock.patch.object(secrets_local.sys, 'platform', 'darwin'), mock.patch.object(secrets_local.subprocess, 'run', run):
            with self.assertRaises(secrets_local.SecretError):
                secrets_local._keyring_set('API_KEY', 'value')


class SessionIdTests(unittest.TestCase):
    def test_a_conversation_id_never_starts_with_a_dash(self):
        for good in ('0f9c2a1e-7b6d-4c1a-9e2f-123456789abc', 'abc.def:1'):
            self.assertTrue(modelswitch.SESSION_ID.fullmatch(good))
        for bad in ('--dangerously-skip-permissions', '-x', '.hidden', ''):
            self.assertFalse(modelswitch.SESSION_ID.fullmatch(bad))


class CodexInstallTests(unittest.TestCase):
    """Erek, Dec 15: `aihub.py install codex` refused its own hook from an earlier install as someone else's notify command."""

    def install(self, config_text, add_fails=False):
        home = Path(tempfile.mkdtemp())
        (home / '.codex').mkdir()
        if config_text is not None:
            (home / '.codex' / 'config.toml').write_text(config_text, encoding='utf-8')
        calls = []
        def run(argv, **kw):
            calls.append(argv)
            if add_fails and argv[:3] == ['codex', 'mcp', 'add'] and calls.count(argv) == 1:
                return subprocess.CompletedProcess(argv, 1, '', 'Error: server ai-workspace already exists')
            return subprocess.CompletedProcess(argv, 0, '', '')
        with mock.patch.object(agents.Path, 'home', return_value=home), mock.patch.object(agents.subprocess, 'run', run), \
             mock.patch.object(aihub, 'enroll', lambda *a, **k: None), contextlib.redirect_stdout(io.StringIO()):
            agents.install(aihub, 'codex')
        return home, calls

    def test_an_older_hook_of_ours_is_replaced_and_the_rest_kept(self):
        old = 'model = "gpt-5.5"\nnotify = ["/usr/bin/python3", "/opt/old/aihub.py", "hook", "codex"]\n\n[mcp_servers.other]\ncommand = "x"\n'
        home, calls = self.install(old, add_fails=True)
        text = (home / '.codex' / 'config.toml').read_text(encoding='utf-8')
        import tomllib
        cfg = tomllib.loads(text)
        self.assertEqual(cfg['notify'][-2:], ['hook', 'codex'])
        self.assertEqual(Path(cfg['notify'][-3]).resolve(), Path(aihub.__file__).resolve())
        self.assertEqual(cfg['model'], 'gpt-5.5'); self.assertEqual(cfg['mcp_servers']['other']['command'], 'x')
        self.assertEqual(text.count('notify'), 1)
        self.assertTrue(list((home / '.codex').glob('config.toml.aihub-backup-*')))
        self.assertIn(['codex', 'mcp', 'remove', 'ai-workspace'], calls)   # the old ai-workspace entry is replaced so --agent codex takes effect
        self.assertEqual(calls[-1][-2:], ['--agent', 'codex'])

    def test_someone_elses_notify_is_still_left_alone(self):
        with self.assertRaisesRegex(RuntimeError, 'Existing Codex notify'):
            self.install('notify = ["notify-send", "Codex done"]\n')

    def test_a_fresh_config_gets_the_hook(self):
        home, calls = self.install(None)
        import tomllib
        self.assertEqual(tomllib.loads((home / '.codex' / 'config.toml').read_text(encoding='utf-8'))['notify'][-2:], ['hook', 'codex'])
        self.assertNotIn(['codex', 'mcp', 'remove', 'ai-workspace'], calls)


if __name__ == '__main__':
    unittest.main()
