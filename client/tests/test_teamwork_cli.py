"""aihub.py lock, unlock, locks and scratchpad (aihubclient/teamwork.py, client aihub-1.30.0): local paths become the project's paths, sections
and folders are sent as the hub expects, the hub's answers are printed with no control characters, someone else's lock or a conflicting check
exits 3, and push prints the save's lock warnings. No network: the hub is a stand-in; hub_tests/terminal_teamwork_cases.py runs the same
commands against a real hub."""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub

teamwork = aihub.client_part('teamwork')
projects = aihub.client_part('projects')
ESC = '\x1b[2J\x1b[31m'


class FakeHub:
    """The parts of aihub.py that teamwork.py uses. answers: op -> an answer, a list of answers in turn, or an exception."""
    def __init__(self, root=None, project='proj1', revision=7, manifest=None, answers=None):
        self.root = root
        self.state = {'project': project, 'revision': revision, 'manifest': manifest or {}}
        self.answers = dict(answers or {})
        self.calls = []
        self.local = {}

    def root_at(self):
        if self.root is None:
            raise RuntimeError('Project not enrolled; run init first')
        return self.root

    def load(self, path):
        if Path(path).name == 'state.json':
            return dict(self.state)
        raise FileNotFoundError(path)

    def api(self, op, _retries=True, _timeout=60, **args):
        self.calls.append((op, args, _retries))
        got = self.answers.get(op, {})
        if isinstance(got, list):
            got = got.pop(0)
        if isinstance(got, Exception):
            raise got
        return got

    def scan(self, root, unlimited=False, left=None):
        return dict(self.local)

    def project_rule(self, root, offline=False):
        return False


def run(hub, verb, *argv, stdin=None):
    """(printed text, exit status) of one command."""
    out = io.StringIO()
    code = 0
    with contextlib.redirect_stdout(out), patch('sys.stdin', io.StringIO(stdin or '')):
        try:
            teamwork.main(hub, verb, list(argv))
        except SystemExit as e:
            code = e.code
    return out.getvalue(), code


class ProjectFolder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve() / 'proj'
        (self.root / '.aihub').mkdir(parents=True)
        (self.root / 'src' / 'lib').mkdir(parents=True)
        (self.root / 'docs').mkdir()
        (self.root / 'src' / 'app.py').write_text('print(1)\n')
        self.cwd = Path(__file__).resolve().parents[1]   # put back afterwards (os.getcwd() fails when an earlier test removed its folder)
        os.chdir(self.root / 'src')

    def tearDown(self):
        os.chdir(self.cwd)
        self.tmp.cleanup()


class PathTests(ProjectFolder):
    def test_local_paths_become_project_paths(self):
        self.assertEqual(teamwork.project_path('app.py', self.root), 'src/app.py')
        self.assertEqual(teamwork.project_path('../docs/guide.md', self.root), 'docs/guide.md')
        self.assertEqual(teamwork.project_path('new_file.py', self.root), 'src/new_file.py')   # a file that doesn't exist yet
        self.assertEqual(teamwork.project_path('lib', self.root), 'src/lib/')                   # a folder that exists
        self.assertEqual(teamwork.project_path('later/', self.root), 'src/later/')              # a trailing slash names a folder
        self.assertEqual(teamwork.project_path(str(self.root / 'docs'), self.root), 'docs/')

    def test_paths_outside_the_project_or_the_project_itself_are_refused(self):
        for bad in ('../..', '..', '../.aihub/state.json', '/etc/passwd', ''):
            with self.assertRaises(ValueError, msg=bad):
                teamwork.project_path(bad, self.root)

    def test_project_paths_for_another_project(self):
        self.assertEqual(teamwork.project_path('src/app.py', None), 'src/app.py')
        self.assertEqual(teamwork.project_path('./docs/', None), 'docs/')
        self.assertEqual(teamwork.project_path('src\\win.py', None), 'src/win.py')
        for bad in ('/abs', 'a/../b', 'C:/x', '.'):
            with self.assertRaises(ValueError, msg=bad):
                teamwork.project_path(bad, None)

    def test_sections_by_suffix_lines_or_heading(self):
        args = teamwork.parser('lock').parse_args(['app.py:3-9', 'app.py:12', '../docs/'])
        self.assertEqual(teamwork.targets(args, self.root), [{'path': 'src/app.py', 'start_line': 3, 'end_line': 9},
                                                             {'path': 'src/app.py', 'start_line': 12, 'end_line': 12}, {'path': 'docs/'}])
        args = teamwork.parser('lock').parse_args(['app.py', '--lines', '4-6'])
        self.assertEqual(teamwork.targets(args, self.root), [{'path': 'src/app.py', 'start_line': 4, 'end_line': 6}])
        args = teamwork.parser('lock').parse_args(['../README.md', '--heading', '## Setup'])
        self.assertEqual(teamwork.targets(args, self.root), [{'path': 'README.md', 'heading': '## Setup'}])
        for argv in (['a.py', 'b.py', '--lines', '1-2'], ['lib', '--lines', '1-2'], ['lib:1-2'], ['a.py:5-2'], ['a.py:1-2', '--lines', '1-2'],
                     ['a.py', '--lines', 'x'], ['a.py', '--lines', '1-2', '--heading', 'h']):
            with self.assertRaises(ValueError, msg=argv):
                teamwork.targets(teamwork.parser('lock').parse_args(argv), self.root)


class LockTests(ProjectFolder):
    def test_lock_sends_project_paths_note_and_holder(self):
        hub = FakeHub(self.root, answers={'lock_files': {'ok': True, 'locks': [
            {'id': 'lk_1', 'path': 'src/app.py', 'kind': 'section', 'start_line': 3, 'end_line': 9, 'heading': '', 'expires': 2e9}]}})
        out, code = run(hub, 'lock', 'app.py:3-9', '--note', 'fixing the parser', '--minutes', '30')
        self.assertEqual(code, 0)
        op, args, _ = hub.calls[0]
        self.assertEqual(op, 'lock_files')
        self.assertEqual(args['project_id'], 'proj1')
        self.assertEqual(args['locks'], [{'path': 'src/app.py', 'start_line': 3, 'end_line': 9, 'note': 'fixing the parser'}])
        self.assertEqual((args['minutes'], args['session'], args['agent'], args['wait_seconds']), (30, '', 'terminal', 0))
        self.assertIn('Locked src/app.py lines 3-9 until', out)
        self.assertIn('lk_1', out)

    def test_someone_elses_lock_exits_3_and_prints_no_control_characters(self):
        hub = FakeHub(self.root, answers={'lock_files': {'ok': False, 'blocked': [{'path': 'src/app.py', 'where': 'src/app.py' + ESC,
                      'held_by': {'label': 'Sam' + ESC, 'session': 's9', 'agent': 'claude'}, 'note': 'rewrite\x1b]0;owned\x07', 'expires': 2e9}]}})
        out, code = run(hub, 'lock', 'app.py')
        self.assertEqual(code, teamwork.BLOCKED)
        self.assertIn('Not locked', out)
        self.assertIn('held by Sam, claude, session s9', out)
        self.assertNotIn('\x1b', out)
        self.assertNotIn('\x07', out)

    def test_wait_keeps_asking_in_steps_the_hub_allows(self):
        blocked = {'ok': False, 'blocked': [{'path': 'src/app.py', 'held_by': {'label': 'Sam'}, 'expires': 2e9}]}
        hub = FakeHub(self.root, answers={'lock_files': [blocked, {'ok': True, 'locks': [{'id': 'lk_2', 'path': 'src/app.py', 'expires': 2e9}]}]})
        out, code = run(hub, 'lock', 'app.py', '--wait', '100')
        self.assertEqual(code, 0)
        self.assertEqual([c[1]['wait_seconds'] for c in hub.calls], [45, 45])
        self.assertIn('Locked src/app.py', out)

    def test_session_and_agent_from_the_environment(self):
        hub = FakeHub(self.root, answers={'lock_files': {'ok': True, 'locks': []}})
        with patch.dict(os.environ, {'AIHUB_SESSION': 'sess-1', 'AIHUB_AGENT': 'codex'}):
            run(hub, 'lock', 'app.py')
        self.assertEqual((hub.calls[0][1]['session'], hub.calls[0][1]['agent']), ('sess-1', 'codex'))

    def test_another_project_takes_project_paths(self):
        hub = FakeHub(self.root, answers={'lock_files': {'ok': True, 'locks': []}})
        run(hub, 'lock', '--project', 'other', 'docs/plan.md')
        self.assertEqual(hub.calls[0][1]['project_id'], 'other')
        self.assertEqual(hub.calls[0][1]['locks'], [{'path': 'docs/plan.md'}])

    def test_outside_a_project_folder_needs_project(self):
        with self.assertRaisesRegex(RuntimeError, 'pass --project'):
            run(FakeHub(None), 'locks')

    def test_an_older_hub_says_which_version_brought_it(self):
        hub = FakeHub(self.root, answers={'locks_list': RuntimeError('Unknown operation')})
        with self.assertRaisesRegex(RuntimeError, 'hub 1.30.0'):
            run(hub, 'locks')
        hub = FakeHub(self.root, answers={'scratchpad_read': RuntimeError('Unknown operation')})
        with self.assertRaisesRegex(RuntimeError, 'hub 1.31.0'):
            run(hub, 'scratchpad')

    def test_unlock(self):
        hub = FakeHub(self.root, answers={'unlock_files': {'released': ['lk_1', 'lk_2'], 'not_yours': [
            {'id': 'lk_3', 'where': 'src/lib/', 'held_by': {'label': 'Sam'}}]}})
        out, _ = run(hub, 'unlock')
        self.assertEqual(hub.calls[0][1], {'project_id': 'proj1', 'lock_ids': None, 'paths': None, 'session': ''})
        self.assertIn('Released 2 locks: lk_1, lk_2', out)
        self.assertIn('Not yours, left alone: src/lib/ held by Sam', out)
        run(hub, 'unlock', 'lib', '--id', 'lk_9')
        self.assertEqual((hub.calls[1][1]['paths'], hub.calls[1][1]['lock_ids']), (['src/lib/'], ['lk_9']))
        with self.assertRaisesRegex(ValueError, '--id'):
            run(hub, 'unlock', 'app.py:3-4')

    def test_locks_marks_mine_and_filters(self):
        rows = [{'id': 'lk_1', 'path': 'src/app.py', 'kind': 'file', 'holder': {'label': 'My PC', 'agent': 'terminal'}, 'note': 'mine\x1b[0m',
                 'expires': 2e9, 'state': 'active', 'mine': True},
                {'id': 'lk_2', 'path': 'docs/', 'kind': 'file', 'holder': {'label': 'Sam'}, 'note': '', 'expires': 2e9, 'state': 'active', 'mine': False}]
        hub = FakeHub(self.root, answers={'locks_list': {'project': 'proj1', 'mode': 'warn', 'locks': rows}})
        out, _ = run(hub, 'locks')
        self.assertIn('* src/app.py  held by My PC, terminal, until', out)
        self.assertIn('  docs/ (folder)  held by Sam', out)
        self.assertIn('* yours', out)
        self.assertNotIn('\x1b', out)
        out, _ = run(hub, 'locks', '--mine', '--json')
        self.assertEqual([r['id'] for r in json.loads(out)['locks']], ['lk_1'])
        self.assertEqual(hub.calls[-1][1]['include_ended'], False)


class ScratchpadTests(ProjectFolder):
    def test_read_is_the_default_oldest_first_and_safe(self):
        entries = [{'id': 'sp_2', 'kind': 'question', 'text': 'Who has app.py?\n\x1b[2Jline two', 'author': {'label': 'Sam'}, 'created': 2e9, 'state': 'open'},
                   {'id': 'sp_1', 'kind': 'intent', 'text': 'rewriting', 'author': {'label': 'My PC', 'session': 's1'}, 'created': 2e9, 'state': 'open',
                    'expires': 2e9, 'paths': [{'path': 'src/app.py', 'start_line': 1, 'end_line': 4}], 'base_revision': 7, 'mine': True}]
        hub = FakeHub(self.root, answers={'scratchpad_read': {'project': 'proj1', 'enabled': True, 'entries': entries}})
        out, _ = run(hub, 'scratchpad', '--open')
        self.assertEqual(hub.calls[0][1], {'project_id': 'proj1', 'since': None, 'open_only': True, 'limit': 20, 'session': ''})
        self.assertLess(out.index('sp_1'), out.index('sp_2'))
        self.assertIn('paths: src/app.py lines 1-4 (on revision 7)', out)
        self.assertIn('    line two', out)
        self.assertIn('--since sp_2', out)
        self.assertNotIn('\x1b', out)
        run(hub, 'scratchpad', 'read', '--since', 'sp_2', '--limit', '5')
        self.assertEqual((hub.calls[1][1]['since'], hub.calls[1][1]['limit']), ('sp_2', 5))
        with self.assertRaises(ValueError):
            run(hub, 'scratchpad', '--limit', '500')

    def test_intent_uses_the_folders_revision_and_is_not_retried(self):
        hub = FakeHub(self.root, revision=12, answers={'scratchpad_post': {'entry': {'id': 'sp_9', 'expires': 2e9, 'base_revision': 12},
                      'overlaps': {'intents': [{'id': 'sp_5', 'author': {'label': 'Sam'}, 'overlaps': ['src/app.py'], 'text': 'also here'}], 'locks': []}}})
        out, _ = run(hub, 'scratchpad', 'intent', 'app.py', '-m', 'refactor', '--keep-open')
        op, args, retries = hub.calls[0]
        self.assertEqual(op, 'scratchpad_post')
        self.assertFalse(retries)
        self.assertEqual(args, {'project_id': 'proj1', 'kind': 'intent', 'session': '', 'agent': 'terminal', 'text': 'refactor',
                                'paths': [{'path': 'src/app.py'}], 'minutes': None, 'close_on_save': False, 'base_revision': 12})
        self.assertIn('Posted intent sp_9', out)
        self.assertIn('intent sp_5 by Sam on src/app.py', out)

    def test_note_question_answer_and_done(self):
        hub = FakeHub(self.root, answers={'scratchpad_post': {'entry': {'id': 'sp_x'}, 'closed': ['sp_1']}})
        run(hub, 'scratchpad', 'note', '-m', 'heads up')
        self.assertEqual(hub.calls[-1][1]['kind'], 'note')
        self.assertNotIn('paths', hub.calls[-1][1])
        run(hub, 'scratchpad', 'question', 'app.py', '-m', '-', stdin='long question\nfrom a pipe\n')
        self.assertEqual((hub.calls[-1][1]['text'], hub.calls[-1][1]['paths']), ('long question\nfrom a pipe', [{'path': 'src/app.py'}]))
        run(hub, 'scratchpad', 'answer', 'sp_q', '-m', 'yes')
        self.assertEqual((hub.calls[-1][1]['kind'], hub.calls[-1][1]['reply_to']), ('answer', 'sp_q'))
        out, _ = run(hub, 'scratchpad', 'done')
        self.assertEqual(hub.calls[-1][1]['text'], 'Done')
        self.assertIn('Closed 1 intent of yours: sp_1', out)
        run(hub, 'scratchpad', 'done', '--id', 'sp_1', '-m', 'saved the parser')
        self.assertEqual((hub.calls[-1][1]['reply_to'], hub.calls[-1][1]['text']), ('sp_1', 'saved the parser'))
        with self.assertRaises(ValueError):
            run(hub, 'scratchpad', 'note', '-m', '   ')

    def test_check_defaults_to_the_folders_changes_and_exits_3_on_conflict(self):
        hub = FakeHub(self.root, revision=4, manifest={'src/app.py': 'a' * 64, 'gone.txt': 'b' * 64},
                      answers={'check_interference': {'verdict': 'conflict', 'base_revision': 4, 'revision': 6,
                                                      'reasons': ['src/app.py is locked by Sam' + ESC]}})
        hub.local = {'src/app.py': 'c' * 64, 'new.txt': 'd' * 64}
        out, code = run(hub, 'scratchpad', 'check')
        self.assertEqual(code, teamwork.BLOCKED)
        self.assertEqual(hub.calls[0][1]['base_revision'], 4)
        self.assertEqual(hub.calls[0][1]['paths'], [{'path': 'new.txt'}, {'path': 'src/app.py'}, {'path': 'gone.txt'}])
        self.assertIn('Verdict: conflict', out)
        self.assertNotIn('\x1b', out)
        hub.answers['check_interference'] = {'verdict': 'clear', 'base_revision': 4, 'revision': 4, 'reasons': []}
        out, code = run(hub, 'scratchpad', 'check', 'app.py:1-3')
        self.assertEqual(code, 0)
        self.assertEqual(hub.calls[-1][1]['paths'], [{'path': 'src/app.py', 'start_line': 1, 'end_line': 3}])
        self.assertIn('Nothing in the way', out)
        with self.assertRaisesRegex(ValueError, '--base'):
            run(FakeHub(None), 'scratchpad', 'check', '--project', 'other', 'a.py')


class ProgramTests(unittest.TestCase):
    def test_options_after_these_verbs_reach_the_module(self):
        self.assertEqual(aihub.split_verb(['--config', 'c.json', 'locks', '--mine']), (['--config', 'c.json', 'locks'], ['--mine']))
        self.assertEqual(aihub.split_verb(['--config=c.json', 'scratchpad']), (['--config=c.json', 'scratchpad'], []))
        self.assertEqual(aihub.split_verb(['push', '--summary', 'x']), (['push', '--summary', 'x'], None))
        args = aihub.build_parser().parse_args(['lock'])
        self.assertEqual((args.cmd, args.rest), ('lock', []))

    def test_the_client_version_is_raised(self):
        self.assertGreaterEqual(tuple(int(x) for x in aihub.CLIENT.split('-')[1].split('.')), (1, 30, 0))

    def test_push_prints_the_saves_lock_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.aihub').mkdir()
            record = {'version': 2, 'meta': {}, 'changed': [], 'deleted': [], 'manifest': {'a.txt': 'e' * 64}}
            (root / '.aihub' / 'pending.json').write_text(json.dumps(record))
            saved = {}

            class Hub:
                def load(self, path): return json.loads(Path(path).read_text())
                def save(self, path, obj): saved['state'] = obj
                def client_part(self, name): return aihub.client_part(name)
                def send_checkpoint(self, root, record):
                    return {'revision': 9, 'warnings': ['Touches a lock held by someone else: a.txt is locked by Sam\x1b[31m until 14:00: mine']}
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                projects.finish_pending(Hub(), root, {'project': 'p', 'revision': 8, 'manifest': {}})
            self.assertIn('Saved checkpoint 9', out.getvalue())
            self.assertIn('Warning: Touches a lock held by someone else: a.txt is locked by Sam until 14:00: mine', out.getvalue())
            self.assertNotIn('\x1b', out.getvalue())
            self.assertEqual(saved['state']['revision'], 9)

    def test_push_refused_by_a_lock_names_it_without_control_characters(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / '.aihub').mkdir()
            (root / '.aihub' / 'pending.json').write_text(json.dumps({'version': 2, 'meta': {}, 'changed': [], 'deleted': [], 'manifest': {}}))

            class Hub:
                def load(self, path): return json.loads(Path(path).read_text())
                def client_part(self, name): return aihub.client_part(name)
                def send_checkpoint(self, root, record):
                    raise RuntimeError('Locked: nothing saved. 1 lock(s) held by others cover what this save changes: a.txt is locked by Sam\x1b]0;x\x07')
            with self.assertRaises(RuntimeError) as got:
                projects.finish_pending(Hub(), root, {'project': 'p', 'revision': 8, 'manifest': {}})
            self.assertEqual(str(got.exception), 'Locked: nothing saved. 1 lock(s) held by others cover what this save changes: a.txt is locked by Sam')
            self.assertFalse((root / '.aihub' / 'pending.json').exists())


if __name__ == '__main__':
    unittest.main()
