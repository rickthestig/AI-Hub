"""Conversations and files with a task (client aihub-1.93.0): a later message runs in the first one's folder and in the agent's own conversation, through
the real command lines of modelswitch.py and stand-ins for claude, codex and opencode that keep records the way those programs do; what cannot go on
says so and runs nothing; files land in the task's folder and nowhere else."""
import base64
import hashlib
import json
import os
import re
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
import modelswitch
from aihubclient import receiver_tidy, task_files, task_talk, tasks
from test_prompt_handoffs import Base

AGENT = r'''#!%(python)s
"""Remembers what it was told, per conversation, as the agent it stands in for keeps it, and answers with all of it."""
import json, os, re, sys, time, uuid
from pathlib import Path
name, args, cwd = Path(sys.argv[0]).name, sys.argv[1:], os.getcwd()
home = Path(os.environ['FAKE_HOME']); said = Path('TASK.md').read_text().split('---', 2)[1].strip() if Path('TASK.md').exists() else ''
(home / 'argv.log').open('a').write(json.dumps([name, *args]) + '\n')
def take(flag): return args[args.index(flag) + 1] if flag in args else ''
if name == 'claude':
    box = home / '.claude' / 'projects' / re.sub(r'[^A-Za-z0-9]', '-', cwd); box.mkdir(parents=True, exist_ok=True); one = take('--resume')
    if one and not (box / (one + '.jsonl')).exists(): sys.exit('No conversation found with session ID: ' + one)
    path = box / ((one or str(uuid.uuid4())) + '.jsonl')
elif name == 'codex':
    box = home / '.codex' / 'sessions' / '2026' / '12' / '22'; box.mkdir(parents=True, exist_ok=True); one = args[args.index('resume') + 1] if 'resume' in args else str(uuid.uuid4())
    path = next(box.glob('*' + one + '*'), box / ('rollout-2026-12-22T10-00-00-' + one + '.jsonl'))
    if not path.exists(): path.write_text(json.dumps({'type': 'session_meta', 'payload': {'id': one, 'cwd': cwd}}) + '\n')
    if not os.environ.get('CODEX_QUIET'): print('OpenAI Codex\n--------\nsession id: ' + one, file=sys.stderr)
else:
    box = home / 'opencode'; box.mkdir(exist_ok=True)
    if args[:2] == ['session', 'list']:
        print(json.dumps([dict(id=p.stem, directory=p.read_text().split('\n')[0], updated=p.stat().st_mtime) for p in box.glob('ses_*')])); sys.exit(0)
    path = box / ((take('--session') or 'ses_' + uuid.uuid4().hex) + '.txt')
    if not path.exists(): path.write_text(cwd + '\n')
if 'usage' in said: sys.exit('usage limit reached')
with path.open('a') as f: f.write(json.dumps({'said': said}) + '\n')
if said == 'make': Path('made.txt').write_text('x')
print(name + ': ' + ' | '.join(json.loads(l)['said'] for l in path.read_text().splitlines() if l.startswith('{"said"')))
'''


@unittest.skipIf(sys.platform == 'win32', 'stand-in agents are scripts')
class TalkTests(Base):
    def setUp(self):
        super().setUp()
        self.home = self.temp / 'home'
        self.bin = self.temp / 'bin'
        self.home.mkdir()
        self.bin.mkdir()
        for name in ('claude', 'codex', 'opencode'):
            p = self.bin / name
            p.write_text(AGENT % {'python': sys.executable})
            p.chmod(p.stat().st_mode | stat.S_IXUSR)
        env = {'FAKE_HOME': str(self.home), 'HOME': str(self.home), 'PATH': str(self.bin), 'CLAUDE_CONFIG_DIR': str(self.home / '.claude'), 'CODEX_HOME': str(self.home / '.codex')}
        self.stack.enter_context(patch.dict(os.environ, env))
        self.stack.enter_context(patch.object(modelswitch, 'load_config', lambda: {'chain': []}))
        self.settings(mode='ask')
        self.told = []
        self.files = {}

    def send(self, said, id, folder=None, agent='claude', resume=None, files=(), **more):
        """One message as the hub hands it out; returns the answer that went back."""
        talk = {'id': 'tk1', 'folder': folder or id, 'resume': bool(folder) if resume is None else resume, 'agent': agent if folder else ''}
        rows = [{'id': k, 'name': n, 'size': len(d), 'sha256': hashlib.sha256(d).hexdigest()} for k, n, d in files]
        self.files.update({k: d for k, n, d in files})
        t = {'id': id, 'from_device': 'web', 'from_label': 'Web portal', 'prompt': said, 'agent': agent, 'created': 0, 'status': 'pending', 'talk': talk, **({'files': rows} if rows else {}), **more}
        api = self.hub({'prompt_handoff_get': t, 'prompt_handoff_claim': dict(t, status='claimed'), 'prompt_handoff_report': {}, 'prompt_handoff_reply': {}, 'talk_report': lambda **a: self.told.append(a) or {},
                        'prompt_handoff_live': RuntimeError('Unknown operation'), 'prompt_handoff_file': lambda handoff_id, file_id: {'data': base64.b64encode(self.files[file_id]).decode()}})
        tasks.run(aihub, id, ms=modelswitch)
        [r] = api.ops('prompt_handoff_reply')
        self.failed = r.get('failed', False)
        return r['reply']

    def argv(self):
        return json.loads((self.home / 'argv.log').read_text().splitlines()[-1])

    def test_each_agent_goes_on_in_its_own_conversation(self):
        for agent in ('claude', 'codex', 'opencode'):
            with self.subTest(agent):
                self.assertEqual(self.send('one', agent + '1', agent=agent), agent + ': one')
                self.assertEqual(self.send('elsewhere', agent + '-other', agent=agent), agent + ': elsewhere')   # another conversation in between
                self.assertEqual(self.send('two', agent + '2', agent + '1', agent), agent + ': one | two')
                self.assertEqual(self.send('three', agent + '3', agent + '1', agent), agent + ': one | two | three')
                self.assertEqual(self.told[-1], {'handoff_id': agent + '3', 'agent': agent})
        self.assertFalse((self.temp / 'tasks' / 'claude2').exists())   # it ran in the first one's folder

    def test_the_command_is_the_usual_one_with_only_the_flags_that_go_on(self):
        self.send('one', 'c1', agent='codex')
        first = self.argv()
        self.send('two', 'c2', 'c1', 'codex')
        second = self.argv()
        self.assertEqual(first[:-1], ['codex', 'exec', '--sandbox', 'workspace-write', '--skip-git-repo-check'])
        self.assertEqual(second[:5] + second[-1:], first[:-1] + [task_talk.NEXT_PROMPT])
        self.assertEqual((second[5], len(second)), ('resume', 8))
        self.send('one', 'd1')
        first = self.argv()
        self.send('two', 'd2', 'd1')
        second = self.argv()
        at = second.index('--resume')
        self.assertEqual([x for i, x in enumerate(second) if i not in (at, at + 1)], [x if x != task_talk.RUN_PROMPT else task_talk.NEXT_PROMPT for x in first])

    def test_a_task_an_older_client_ran_can_go_on(self):
        for agent in ('claude', 'codex', 'opencode'):
            with patch.dict(os.environ, {'CODEX_QUIET': '1'}):
                self.send('one', agent + 'x', agent=agent)
                (self.temp / 'tasks' / (agent + 'x') / task_talk.NOTE).unlink()
                self.assertEqual(self.send('two', agent + 'y', agent + 'x', agent), agent + ': one | two')
        self.assertEqual(self.send('two', 'z', 'codexx', ''), 'codex: one | two | two')   # the agent read from its log
        (self.temp / 'tasks' / 'codexx' / task_talk.NOTE).unlink()
        self.assertEqual(self.send('again', 'z2', 'codexx', ''), 'codex: one | two | two | again')

    def test_what_cannot_go_on_says_so_and_runs_nothing(self):
        self.assertIn('folder of this conversation is no longer', self.send('two', 'n2', 'n1'))
        self.assertTrue(self.failed)
        self.assertIn('no longer on the computer', self.told[-1]['gone'])
        for agent in ('claude', 'codex', 'opencode'):
            self.send('one', agent + '1', agent=agent)
        import shutil
        for gone in ('.claude', '.codex', 'opencode'):
            shutil.rmtree(self.home / gone)
        (self.home / '.claude' / 'projects' / re.sub(r'[^A-Za-z0-9]', '-', str((self.temp / 'tasks' / 'claude1').resolve()))).mkdir(parents=True)
        runs = len((self.home / 'argv.log').read_text().splitlines())
        for agent in ('claude', 'codex', 'opencode'):
            with self.subTest(agent):
                self.assertIn('no longer has this conversation', self.send('two', agent + '2', agent + '1', agent))
                self.assertTrue(self.failed)
                self.assertIn('no longer has this conversation', self.told[-1]['gone'])
        ran = [json.loads(x) for x in (self.home / 'argv.log').read_text().splitlines()[runs:]]
        self.assertEqual([r for r in ran if r[1:3] != ['session', 'list']], [])
        (self.bin / 'claude').unlink()
        self.assertIn('Claude Code had this conversation', self.send('two', 'claude3', 'claude1'))

    def test_the_agent_says_it_is_gone(self):
        self.send('one', 'a1')
        with patch.object(task_talk, '_claude_session', lambda folder: 'not-there'):
            self.assertIn('no longer has this conversation', self.send('two', 'a2', 'a1'))
        self.assertTrue(self.told[-1].get('gone'))

    def test_out_of_usage_never_goes_to_another_agent_with_half_the_story(self):
        self.send('one', 'u1')
        got = self.send('usage', 'u2', 'u1')
        self.assertIn('out of usage (Claude Code)', got)
        self.assertNotIn('gone', self.told[-1])
        self.assertEqual(self.send('two', 'u3', 'u1'), 'claude: one | two')
        self.assertTrue(self.send('usage', 'u4', agent='claude').startswith('Could not do it'))   # a first message may go down the list, as any task does

    def test_the_answer_names_only_what_this_message_made(self):
        self.assertIn('made.txt', self.send('make', 'm1'))
        old = time.time() - 60
        os.utime(self.temp / 'tasks' / 'm1' / 'made.txt', (old, old))
        self.assertNotIn('made.txt', self.send('two', 'm2', 'm1'))

    def test_one_message_at_a_time_in_a_folder(self):
        self.send('one', 'l1')
        lock = tasks._lock_path('talk-l1')
        lock.write_text(str(os.getppid()))   # a process that is alive
        usual = task_talk.alone
        with patch.object(task_talk, 'alone', lambda hub, t: usual(hub, t, wait=0)):
            self.assertIn('still being worked on', self.send('two', 'l2', 'l1'))
        lock.unlink()
        self.assertEqual(self.send('three', 'l3', 'l1'), 'claude: one | three')
        self.assertFalse(lock.exists())

    def test_files_land_in_the_folder_and_are_named(self):
        self.send('look', 'f1', files=[('a', 'shot.png', b'one'), ('b', '../../../evil.txt', b'two'), ('c', 'shot.png', b'three'), ('d', 'C:\\Windows\\con', b'four')])
        folder = self.temp / 'tasks' / 'f1'
        self.assertEqual({p.name: p.read_bytes() for p in (folder / 'files').iterdir()}, {'shot.png': b'one', 'evil.txt': b'two', 'shot (2).png': b'three', 'file': b'four'})
        text = (folder / 'TASK.md').read_text()
        self.assertTrue(all(x in text for x in ('- files/shot.png (3 bytes)', '- files/shot (2).png', '- files/evil.txt')))
        self.assertFalse(receiver_tidy.holds_work(folder))
        (folder / 'files' / 'shot.png').write_bytes(b'changed by the agent')
        self.assertTrue(receiver_tidy.holds_work(folder))
        self.send('and this', 'f2', 'f1', files=[('e', 'shot.png', b'five'), ('c', 'shot.png', b'three')])   # the changed one stays, and one that is there is not sent again
        self.assertEqual((folder / 'files' / 'shot.png').read_bytes(), b'changed by the agent')
        self.assertEqual((folder / 'files' / 'shot (3).png').read_bytes(), b'five')
        self.assertFalse((folder / 'files' / 'shot (4).png').exists())
        self.assertIn('- files/shot (2).png', (folder / 'TASK.md').read_text())

    def test_a_link_the_agent_left_leads_nowhere(self):
        self.send('one', 'k1')
        out = self.temp / 'outside'
        out.mkdir()
        (self.temp / 'tasks' / 'k1' / 'files').symlink_to(out)
        self.send('two', 'k2', 'k1', files=[('a', 'x.txt', b'x')])
        self.assertEqual(list(out.iterdir()), [])
        self.assertEqual((self.temp / 'tasks' / 'k1' / 'files' / 'x.txt').read_bytes(), b'x')

    def test_a_file_that_does_not_come_fails_the_task(self):
        t = {'id': 'g2', 'files': [{'id': 'a', 'name': 'x.txt', 'size': 1, 'sha256': 'no'}]}
        self.hub({'prompt_handoff_file': {'data': base64.b64encode(b'x').decode()}})
        with self.assertRaisesRegex(RuntimeError, 'x.txt that came with it: it arrived damaged'):
            task_files.fetch(aihub, t, Path(tempfile.mkdtemp()))
        self.hub({'prompt_handoff_file': RuntimeError('That prompt handoff is not yours')})
        with self.assertRaisesRegex(RuntimeError, 'Could not fetch the file x.txt'):
            task_files.fetch(aihub, t, Path(tempfile.mkdtemp()))

    def test_the_folder_of_a_conversation_stays_as_long_as_its_messages(self):
        self.send('one', 'old1')
        for i in range(receiver_tidy.KEEP_NEWEST + 1):
            (self.temp / 'tasks' / f'new{i}').mkdir()
        folder = self.temp / 'tasks' / 'old1'
        def age(days):
            at = time.time() - days * 86400
            for p in [*folder.rglob('*'), folder]:
                os.utime(p, (at, at))
        age(20)
        receiver_tidy.clean_tasks(aihub)
        self.assertTrue(folder.exists())
        age(31)
        receiver_tidy.clean_tasks(aihub)
        self.assertFalse(folder.exists())

    def test_the_question_on_the_screen_names_the_files(self):
        q = tasks.question({'from_label': 'Web portal', 'prompt': 'Look', 'files': [{'name': 'a.png'}, {'name': '../b.txt'}]})
        self.assertIn('With 2 files: a.png, b.txt', q)
        self.assertNotIn('With', tasks.question({'prompt': 'Look'}))


if __name__ == '__main__':
    unittest.main()
