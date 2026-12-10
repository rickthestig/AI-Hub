"""Secrets stay on computers (aihubclient/secrets_local.py, client aihub-1.39.0, hub 1.99.0): values are kept here, filled into runs only for
names the hub lists AND projects this computer allowed, scrubbed from what goes back, and a push refuses a file that holds one. The hub only
hears names. No network and no keychain: the hub is a stand-in and values use the "stored" and "env" stores. The values are made up."""
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

CLIENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLIENT))
import aihub  # noqa: E402

sl = aihub.client_part('secrets_local')
receiver = aihub.client_part('receiver')
VALUE = 'tst-' + 'q7Rk2mWv9xLp4nZc8bTd'   # made up


class FakeHub:
    def __init__(self, answers=None, project='proj1', root=None):
        self.dir = Path(tempfile.mkdtemp())
        self.CONFIG = self.dir / 'config.json'
        self.answers = dict(answers or {})
        self.calls = []
        self.project, self.root = project, root
        self.logged = []

    def api(self, op, _retries=True, _timeout=60, **args):
        self.calls.append((op, args))
        got = self.answers.get(op, {})
        if isinstance(got, Exception):
            raise got
        return got(**args) if callable(got) else got

    def log(self, *a):
        self.logged.append(' '.join(map(str, a)))

    def root_at(self):
        if not self.root:
            raise RuntimeError('Project not enrolled; run init first')
        return self.root

    def load(self, path):
        return {'project': self.project}

    # what receiver.run_commands uses
    def command_list(self, commands):
        return aihub.command_list(commands)

    def secret_env(self, project, use='', agent=''):
        return sl.environ(self, project, use, agent)

    def secret_scrub(self, text, values):
        return sl.scrub(text, values)


class SecretsLocalTests(unittest.TestCase):
    def test_a_value_is_kept_here_privately_and_the_record_holds_no_value(self):
        hub = FakeHub()
        sl.set_secret(hub, 'OPENAI_API_KEY', VALUE, 'stored', projects=['proj1'])
        rec_path, val_path = sl.paths(hub)
        self.assertNotIn(VALUE, rec_path.read_text())
        self.assertEqual(json.loads(val_path.read_text()), {'OPENAI_API_KEY': VALUE})
        if os.name == 'posix':
            self.assertEqual(stat.S_IMODE(val_path.stat().st_mode), 0o600)
            self.assertEqual(stat.S_IMODE(rec_path.stat().st_mode), 0o600)
        for bad in ('lower', 'PATH', 'AIHUB_TOKEN', 'LD_PRELOAD', '1ABC'):
            with self.subTest(bad=bad), self.assertRaises(sl.SecretError):
                sl.set_secret(hub, bad, VALUE, 'stored', projects=['proj1'])
        with self.assertRaisesRegex(sl.SecretError, 'Name the project'):
            sl.set_secret(hub, 'OTHER_KEY', VALUE, 'stored')
        sl.remove_secret(hub, 'OPENAI_API_KEY')
        self.assertEqual(json.loads(val_path.read_text()), {})

    def test_a_run_gets_only_names_the_hub_lists_and_this_computer_allowed(self):
        hub = FakeHub({'secret_names_for': lambda project_id, use, agent: {
            'names': ['OPENAI_API_KEY', 'STRIPE_KEY', 'NOT_HERE'], 'required': []}})
        sl.set_secret(hub, 'OPENAI_API_KEY', VALUE, 'stored', projects=['proj1'])
        sl.set_secret(hub, 'STRIPE_KEY', VALUE + 'x', 'stored', projects=['other'])   # not allowed for proj1 here
        env, missing = sl.fill(hub, 'proj1', 'tasks', 'claude')
        self.assertEqual(env, {'OPENAI_API_KEY': VALUE, 'AIHUB_SECRET_NAMES': 'OPENAI_API_KEY'})
        self.assertEqual(sorted(missing), ['NOT_HERE', 'STRIPE_KEY'])
        self.assertEqual(hub.calls[-1], ('secret_names_for', {'project_id': 'proj1', 'use': 'tasks', 'agent': 'claude'}))
        sl.set_secret(hub, 'OPENAI_API_KEY', VALUE, 'stored', agents=['codex'])   # only Codex runs get it now
        self.assertEqual(sl.fill(hub, 'proj1', 'tasks', 'claude')[0], {})
        self.assertIn('OPENAI_API_KEY', sl.fill(hub, 'proj1', 'tasks', 'codex')[0])
        self.assertEqual(sl.fill(hub, '', 'tasks'), ({}, []))   # no project: nothing is asked
        hub.answers['secret_names_for'] = {'names': ['NOT_HERE'], 'required': ['NOT_HERE']}
        with self.assertRaisesRegex(sl.SecretError, 'aihub.py secrets set NOT_HERE --project proj1'):
            sl.fill(hub, 'proj1', 'tasks')
        hub.answers['secret_names_for'] = RuntimeError('Unknown operation')   # an older hub
        self.assertEqual(sl.fill(hub, 'proj1', 'tasks'), ({}, []))

    def test_a_hub_cannot_ask_for_a_system_variable(self):
        hub = FakeHub({'secret_names_for': {'names': ['PATH', 'AIHUB_CONFIG', 'bad name'], 'required': []}})
        with patch.dict(os.environ, {'PATH': os.environ.get('PATH', '')}):
            self.assertEqual(sl.fill(hub, 'proj1'), ({}, []))

    def test_env_and_file_stores_read_where_they_point(self):
        hub = FakeHub({'secret_names_for': {'names': ['FROM_ENV', 'FROM_FILE'], 'required': []}})
        f = hub.dir / 'token.txt'
        f.write_text(VALUE + '\nsecond line\n')
        with patch.dict(os.environ, {'MY_OWN_VAR': VALUE + 'e'}):
            sl.set_secret(hub, 'FROM_ENV', None, 'env', 'MY_OWN_VAR', projects=['proj1'])
            sl.set_secret(hub, 'FROM_FILE', None, 'file', str(f), all_projects=True)
            env, _ = sl.fill(hub, 'proj1')
        self.assertEqual((env['FROM_ENV'], env['FROM_FILE']), (VALUE + 'e', VALUE))
        self.assertFalse(sl.paths(hub)[1].exists())   # nothing copied into the stored file

    def test_values_are_scrubbed_from_what_goes_back(self):
        self.assertEqual(sl.scrub(f'key={VALUE} and {VALUE}x', {'OPENAI_API_KEY': VALUE}), 'key=[secret OPENAI_API_KEY] and [secret OPENAI_API_KEY]x')
        self.assertEqual(sl.scrub(f'a {VALUE}', [VALUE]), 'a [secret]')
        hub = FakeHub({'secret_names_for': {'names': ['OPENAI_API_KEY'], 'required': []}})
        sl.set_secret(hub, 'OPENAI_API_KEY', VALUE, 'stored', projects=['proj1'])
        py = sys.executable
        ok, out = receiver.run_commands(hub, [[py, '-c', 'import os; print("got", os.environ["OPENAI_API_KEY"], os.environ["AIHUB_SECRET_NAMES"])']],
                                        str(hub.dir), project='proj1', use='deploys')
        self.assertTrue(ok, out)
        self.assertIn('got [secret OPENAI_API_KEY] OPENAI_API_KEY', out)
        self.assertNotIn(VALUE, out)
        self.assertEqual(hub.calls[-1][1]['use'], 'deploys')
        ok, out = receiver.run_commands(hub, [[py, '-c', 'import os; print(os.environ.get("OPENAI_API_KEY"))']], str(hub.dir))   # no project
        self.assertEqual(out.splitlines()[-1], 'None')
        hub.answers['secret_names_for'] = {'names': ['MISSING_ONE'], 'required': ['MISSING_ONE']}
        ok, out = receiver.run_commands(hub, [[py, '-c', 'print(1)']], str(hub.dir), project='proj1', use='actions')
        self.assertFalse(ok)
        self.assertIn('aihub.py secrets set MISSING_ONE', out)

    def test_a_push_refuses_a_file_that_holds_a_kept_value(self):
        hub = FakeHub()
        sl.set_secret(hub, 'OPENAI_API_KEY', VALUE, 'stored', projects=['proj1'])
        root = hub.dir / 'proj'
        root.mkdir()
        (root / 'ok.py').write_text('key = os.environ["OPENAI_API_KEY"]\n')
        (root / 'bad.env').write_text(f'OPENAI_API_KEY={VALUE}\n')
        (root / 'bad.json').write_text(json.dumps({'k': VALUE}))
        sl.guard(hub, root, ['ok.py'])
        with self.assertRaises(sl.SecretError) as e:
            sl.guard(hub, root, ['ok.py', 'bad.env', 'bad.json'])
        self.assertIn('bad.env holds the value of OPENAI_API_KEY', str(e.exception))
        self.assertIn('bad.json holds the value of OPENAI_API_KEY', str(e.exception))
        self.assertNotIn(VALUE, str(e.exception))
        self.assertEqual(sl.guard_text(hub, f'+token: "{VALUE}"'), {'OPENAI_API_KEY'})
        self.assertEqual(sl.guard_text(FakeHub(), VALUE), set())   # nothing kept: nothing to find

    def test_the_hub_hears_names_never_values(self):
        sent = []

        def answer(presence):
            sent.append(presence)
            return {'kept': 1, 'hub': ['SENTRY_DSN'], 'projects': {'proj1': ['OPENAI_API_KEY'], 'proj2': ['OPENAI_API_KEY']}}
        hub = FakeHub({'secret_presence_report': answer})
        sl.set_secret(hub, 'OPENAI_API_KEY', VALUE, 'stored', projects=['proj1'])
        sl.report(hub, force=True)
        self.assertEqual(len(sent), 2)   # the first report learnt which names the hub lists, so it went again at once
        rows = {(r['project'], r['name']): r for r in sent[-1]}
        self.assertEqual(rows[('proj1', 'OPENAI_API_KEY')], {'project': 'proj1', 'name': 'OPENAI_API_KEY', 'has': True, 'store': 'stored'})
        self.assertFalse(rows[('proj2', 'OPENAI_API_KEY')]['has'])   # kept here, but not for that project
        self.assertFalse(rows[('', 'SENTRY_DSN')]['has'])
        self.assertNotIn(VALUE, json.dumps(sent))
        self.assertIsNone(sl.report(hub))   # nothing changed and it was just sent
        self.assertEqual(len(sent), 2)
        hub.answers['secret_presence_report'] = RuntimeError('Unknown operation')
        self.assertIsNone(sl.report(hub, force=True))

    def test_the_command_line(self):
        hub = FakeHub({'secret_names_for': {'names': ['OPENAI_API_KEY'], 'required': []},
                       'secret_presence_report': {'kept': 0, 'hub': [], 'projects': {}}}, root=Path(tempfile.mkdtemp()))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), patch('sys.stdin', io.StringIO(VALUE + '\n')):
            self.assertEqual(sl.main(hub, ['set', 'OPENAI_API_KEY', '--from', 'stored']), 0)   # this folder's project
            self.assertEqual(sl.main(hub, ['list']), 0)
            self.assertEqual(sl.main(hub, ['check']), 0)
        text = out.getvalue()
        self.assertIn('Kept OPENAI_API_KEY in stored on this computer, for proj1', text)
        self.assertIn('OPENAI_API_KEY: stored · proj1', text)
        self.assertIn('OPENAI_API_KEY: ready', text)
        self.assertNotIn(VALUE, text)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(sl.main(hub, ['remove', 'NOPE']), 1)
        self.assertIn('NOPE is not kept here', err.getvalue())

    def test_aihub_passes_the_secrets_verb_through(self):
        argv, rest = aihub.split_verb(['secrets', 'run', '--project', 'p', '--', 'npm', 'test'])
        self.assertEqual((argv, rest), (['secrets'], ['run', '--project', 'p', '--', 'npm', 'test']))
        self.assertGreaterEqual(tuple(int(x) for x in aihub.CLIENT.split('-')[1].split('.')), (1, 39, 0))   # secrets came in aihub-1.39.0
        for fn in ('secret_env', 'secret_scrub', 'secrets_guard', 'secrets_in', 'report_secrets'):
            self.assertTrue(callable(getattr(aihub, fn)))


if __name__ == '__main__':
    unittest.main()
