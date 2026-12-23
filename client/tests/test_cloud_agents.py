"""Cloud agents on a computer (client aihub-1.95.0, aihubclient/cloud_agents.py): what this computer can start is read from the programs' own help, the
result comes from a branch with nothing of it run, and the hub hears whether the provider took a task before anything can go wrong here. Git is real,
against a folder that plays GitHub; Codex is a stand-in that prints what its documentation says."""
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import cloud_agents as ca, task_lease
from test_prompt_handoffs import Base

HELP = 'Options:\n      --cloud\n      --cloud-env <ID>\n      --json\n  -m, --model <MODEL>\n'
CODEX = r'''#!%(python)s
import os, sys, time
from pathlib import Path
here, args = Path(sys.argv[0]).parent, sys.argv[1:]
name = '_'.join(a.strip('-') for a in args[:2]) if args[:2] != ['exec', '--cloud'] else 'run'
if name == 'run': (here / 'got.txt').write_text(' '.join(args) + '\n' + sys.stdin.read())
f = here / (name + '.txt')
if not f.exists(): sys.exit(2)
text = f.read_text(); code, _, text = text.partition('\n'); print(text, flush=True)
if code == 'wait': time.sleep(600)
sys.exit(int(code))
'''


@unittest.skipIf(sys.platform == 'win32' or not shutil.which('git'), 'stand-ins are scripts, and git is needed')
class CloudTests(Base):
    def setUp(self):
        super().setUp()
        self.settings()
        self.box = self.temp / 'bin'
        self.box.mkdir()
        self.folder = self.temp / 'tasks' / 'p1'
        (self.box / 'codex').write_text(CODEX % {'python': sys.executable})
        (self.box / 'codex').chmod(0o755)
        self.says(version='0\ncodex-cli 0.178.0', exec_help='0\n' + HELP, login_help='0\n  status  Show it', login_status='0\nLogged in using ChatGPT')
        self.stack.enter_context(patch.object(ca, '_program', lambda name: str(self.box / name) if (self.box / name).exists() else None))
        self.stack.enter_context(patch.object(ca, 'LOOK', 0.2))
        self.github = self.temp / 'github' / 'octo' / 'app.git'
        self.work = self.temp / 'work'
        for d in (self.github, self.work):
            d.mkdir(parents=True)
        self.git('init', '-q', '--bare', '-b', 'main', cwd=self.github)
        self.git('init', '-q', '-b', 'main')
        self.git('remote', 'add', 'origin', str(self.github))
        (self.temp / 'gitconfig').write_text(f'[url "file://{self.temp}/github/"]\n insteadOf = https://github.com/\n')
        self.stack.enter_context(patch.dict(os.environ, {'GIT_CONFIG_GLOBAL': str(self.temp / 'gitconfig'), 'OPENAI_API_KEY': 'x'}))
        self.stack.enter_context(patch.object(ca, 'PROTOCOLS', 'https:file'))
        self.first = self.commit('main', **{'app/a.txt': 'one\ntwo\n', 'other.txt': 'x\n'})
        self.api = self.hub({'cloud_report': lambda **a: {'stop': False, **({'revision': {self.first: 4}.get(a['sha'])} if a.get('sha') else {})},
                             'propose_change': lambda **a: {'id': 'change:1'}})

    def says(self, **files):
        for name, text in files.items():
            (self.box / (name + '.txt')).write_text(text)

    def git(self, *args, cwd=None):
        return subprocess.run(['git', '-c', 'user.name=t', '-c', 'user.email=t@example.invalid', *args], cwd=cwd or self.work, check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, branch, **files):
        for name, text in files.items():
            path = self.work / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(text if isinstance(text, bytes) else text.encode())
        self.git('add', '-A')
        self.git('commit', '-qm', branch)
        self.git('push', '-q', 'origin', 'HEAD:refs/heads/' + branch)
        return self.git('rev-parse', 'HEAD')

    def task(self, **cloud):
        return {'id': 'p1', 'project': 'proj', 'prompt': 'Do it', 'from_device': 'web', 'model': '',
                'cloud': {'mode': 'start', 'provider': 'codex-cloud', 'repo': 'octo/app', 'base': 'main', 'base_sha': self.first, 'folder': '', 'branch': 'aihub/x', 'pull': 0,
                          'environment': '', 'minutes': 5, **cloud}}

    def run_it(self, **cloud):
        return ca.execute(aihub, self.task(**cloud), self.folder)

    def edits(self):
        return {e['path']: e for e in self.api.ops('propose_change')[0]['edits']}

    # what this computer can start
    def test_the_programs_say_what_they_can(self):
        self.assertEqual(ca.probe(aihub)['codex'], {'ok': True, 'version': '0.178.0', 'why': ''})
        self.says(exec_help='0\n      --json\n', version='0\ncodex-cli 0.170.0')
        got = ca.probe(aihub)['codex']
        self.assertFalse(got['ok'])
        self.assertIn('Codex 0.170.0 has no command to start a cloud task', got['why'])
        self.says(exec_help='0\n' + HELP, login_status='0\nLogged in using an API key - sk-***')
        self.assertIn('needs your ChatGPT sign-in', ca.probe(aihub)['codex']['why'])
        self.says(login_status='1\nNot logged in')
        self.assertIn('not signed in', ca.probe(aihub)['codex']['why'])
        self.says(login_help='0\nno such thing')
        self.assertTrue(ca.probe(aihub)['codex']['ok'])   # a version that cannot say: the start does
        (self.box / 'codex').unlink()
        self.assertIn('not installed', ca.probe(aihub)['codex']['why'])
        self.settings(cloud='off')
        self.assertFalse(any(v['ok'] for v in ca.probe(aihub).values()))
        with self.assertRaisesRegex(RuntimeError, 'says no'):
            self.run_it()

    def test_the_older_name_of_the_environment_option(self):
        self.says(exec_help='0\n  --cloud\n  --env <ENV_ID>\n  --json\n', run='1\n')
        with self.assertRaises(RuntimeError):
            self.run_it(environment='env_1')
        self.assertTrue((self.box / 'got.txt').read_text().startswith('exec --cloud --json --env env_1 -\nDo it'))
        self.says(exec_help='0\n  --cloud\n  --json\n')
        with self.assertRaisesRegex(RuntimeError, 'no option for a cloud environment'):
            self.run_it(environment='env_1')

    # how it ends
    def lines(self, *events, code='0'):
        self.says(run=code + '\n' + '\n'.join(json.dumps(e) for e in events))

    def test_whether_the_provider_took_it_decides_what_the_hub_hears(self):
        started = {'type': 'thread.started', 'thread_id': 'thread-1'}
        states = lambda: [a.get('state') for a in self.api.ops('cloud_report') if a.get('state')]
        self.lines(code='1')
        with self.assertRaisesRegex(RuntimeError, 'without saying whether it took the task: it ended with status 1'):
            self.run_it()
        self.assertEqual(states(), ['starting'])   # it may have
        self.lines({'type': 'error', 'message': "You've hit your usage limit."}, code='1')
        with self.assertRaisesRegex(RuntimeError, 'Codex Cloud: You.ve hit your usage limit'):
            self.run_it()
        self.assertEqual(states(), ['starting', 'starting', 'failed'])
        self.lines(started, {'type': 'error', 'message': 'connection lost'}, code='1')
        with self.assertRaisesRegex(RuntimeError, 'stopped following the cloud task: connection lost'):
            self.run_it()
        self.assertEqual(states()[-1], 'running')   # it may still be working
        self.lines(started, {'type': 'turn.failed', 'error': {'message': 'the model gave up'}}, code='1')
        with self.assertRaisesRegex(RuntimeError, 'the cloud task failed: the model gave up'):
            self.run_it()
        self.assertEqual(states()[-1], 'running')   # it was taken, so it is not told as one that never started
        self.lines({'type': 'turn.failed', 'error': {'message': 'no such environment'}}, code='1')
        with self.assertRaisesRegex(RuntimeError, 'Codex Cloud: no such environment'):
            self.run_it()
        self.assertEqual(states()[-1], 'failed')
        self.lines(started, {'type': 'turn.completed', 'usage': {'input_tokens': 5, 'output_tokens': 2}})
        with self.assertRaisesRegex(RuntimeError, 'It finished, but there is no branch aihub/x'):
            self.run_it()
        self.assertEqual(self.api.ops('cloud_report')[-1]['tokens'], 7)

    def test_nothing_starts_without_the_hubs_answer(self):
        self.lines({'type': 'thread.started', 'thread_id': 'thread-1'}, {'type': 'turn.failed', 'error': {'message': 'no'}}, code='1')
        ran = self.box / 'got.txt'
        away = RuntimeError('Cannot reach the hub')
        away.__cause__ = aihub.TransientError('away')
        answers = {'said': [away, {'stop': False, 'wait': True}]}

        def report(**a):
            got = answers['said'].pop(0) if a.get('state') == 'starting' and answers['said'] else {'stop': False}
            if isinstance(got, Exception):
                raise got
            return got
        self.api.answers['cloud_report'] = report
        with patch.object(ca, 'ASK', 5), self.assertRaisesRegex(RuntimeError, 'the cloud task failed: no'):
            self.run_it()   # a lost answer and a board that is still writing are asked again
        self.assertEqual([a['state'] for a in self.api.ops('cloud_report')[:3]], ['starting'] * 3)
        ran.unlink()
        answers['said'] = [away] * 999
        with patch.object(ca, 'ASK', 0), self.assertRaisesRegex(RuntimeError, 'Nothing was started: Cannot reach the hub'):
            self.run_it()
        answers['said'] = [RuntimeError('Cloud agents were turned off')]
        with self.assertRaisesRegex(RuntimeError, 'turned off'):
            self.run_it()
        answers['said'] = [{'stop': True}]
        with self.assertRaises(task_lease._LeaseLost):
            self.run_it()
        self.assertFalse(ran.exists())

    def test_a_stop_ends_the_program_here(self):
        self.lines({'type': 'thread.started', 'thread_id': 'thread-1'}, code='wait')
        self.api.answers['cloud_report'] = lambda **a: {'stop': bool(a.get('thread'))}
        with self.assertRaises(task_lease._LeaseLost):
            self.run_it()
        self.assertFalse((self.folder / 'cloud-start').exists())

    # what comes back
    def test_only_what_the_branch_changed_and_only_the_projects_folder(self):
        self.git('checkout', '-q', '-b', 'side')
        self.commit('aihub/x', **{'app/a.txt': 'one\nTWO\n', 'app/new.txt': 'n\n', 'README.md': 'outside\n'})
        self.git('checkout', '-q', 'main')
        self.commit('main', **{'app/b.txt': 'someone else\n'})   # the project's branch went on meanwhile
        got = self.run_it(mode='fetch', folder='app')
        self.assertEqual((sorted(self.edits()), self.api.ops('propose_change')[0]['base_revision'], self.api.ops('propose_change')[0]['worker_handoff']), (['a.txt', 'new.txt'], 4, 'p1'))
        self.assertIn('1 file outside the project', got)
        self.assertFalse((self.folder / 'cloud-repo.git').exists())

    def test_what_cannot_come_back_says_why_and_stages_nothing(self):
        self.commit('aihub/x', **{'pic.bin': b'\x00\x01\x02'})
        with self.assertRaisesRegex(RuntimeError, 'binary'):
            self.run_it(mode='fetch')
        self.commit('aihub/y', **{'pic.bin': b'plain', 'k.txt': 'the-hidden-value-1234'})
        with patch.object(aihub, 'secrets_in', lambda text: {'MY_KEY'} if 'the-hidden-value-1234' in text else set()):
            with self.assertRaisesRegex(RuntimeError, 'holds the value of MY_KEY'):
                self.run_it(mode='fetch', branch='aihub/y')
        self.api.answers['cloud_report'] = {'stop': False, 'revision': None}
        with self.assertRaisesRegex(RuntimeError, 'does not know as one of its revisions'):
            self.run_it(mode='fetch', branch='aihub/y')
        with self.assertRaisesRegex(RuntimeError, 'cannot read octo/gone on GitHub'):
            self.run_it(mode='fetch', repo='octo/gone')
        self.assertEqual(self.api.ops('propose_change'), [])

    def test_nothing_changed_is_an_answer(self):
        self.git('push', '-q', 'origin', 'HEAD:refs/pull/7/head')
        self.assertIn('changes no file of this project', self.run_it(mode='fetch', pull=7))


if __name__ == '__main__':
    unittest.main()
