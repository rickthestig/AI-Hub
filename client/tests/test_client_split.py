"""The split client: aihub.py and modelswitch.py keep a name for every function that moved to aihubclient/, and a computer that has the
programs without the modules fetches the missing ones (the same version only, checked against the hub's hashes)."""
import ast
import contextlib
import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

CLIENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLIENT))
import aihub
import modelswitch

PARTS = {'aihub': ('projects', 'delta', 'agents', 'token_usage', 'kit', 'receiver', 'conversations',
                   'agent_catalog', 'signin', 'transfer', 'agent_keys', 'receiver_desktop', 'receiver_handoffs'),   # the last six: client aihub-1.57.0
         'modelswitch': ('switch_launch', 'switch_back', 'switch_handoffs', 'switch_usage', 'switch_return')}   # switch_return: client aihub-1.57.0


def hub_file(text):
    return {'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(), 'text': text}


class SplitTests(unittest.TestCase):
    def test_every_moved_function_keeps_its_name_on_the_program(self):
        for program, parts in PARTS.items():
            module = {'aihub': aihub, 'modelswitch': modelswitch}[program]
            first = 'hub' if program == 'aihub' else 'ms'
            for part in parts:
                tree = ast.parse((CLIENT / 'aihubclient' / f'{part}.py').read_text(encoding='utf-8'))
                names = [n for n in tree.body if isinstance(n, ast.FunctionDef)]
                self.assertTrue(names, part)
                self.assertFalse([n for n in tree.body if not isinstance(n, (ast.FunctionDef, ast.Import, ast.ImportFrom, ast.Expr))],
                                 f'{part}.py keeps no state of its own')
                for fn in names:
                    self.assertEqual(fn.args.args[0].arg, first, f'{part}.{fn.name}')
                    self.assertTrue(callable(getattr(module, fn.name, None)), f'{program}.{fn.name} is missing')
                    self.assertEqual(getattr(aihub.client_part(part), fn.name).__module__, f'aihubclient.{part}')

    def test_a_moved_function_sees_what_a_test_patches_on_the_program(self):
        root = Path(tempfile.gettempdir()).resolve()
        self.assertEqual(aihub.local_path(root, 'a.txt'), root / 'a.txt')
        with patch.object(aihub, 'safe_name', return_value=False) as safe:   # local_path (projects.py) calls safe_name through the program
            with self.assertRaisesRegex(RuntimeError, 'Unsafe file path'):
                aihub.local_path(root, 'a.txt')
        safe.assert_called_once_with('a.txt')
        with patch.object(aihub, 'SKIP', {'secret'}):   # and reads its settings live
            self.assertFalse(aihub.safe_name('secret/a.txt'))
        with patch.object(modelswitch, 'LAST_OPENED', 'before', create=True):
            modelswitch.HERE.LAST_OPENED = 'after'   # how a moved function sets a program global (cmd_pickup)
            self.assertEqual(modelswitch.LAST_OPENED, 'after')


    def test_claude_skill_use_still_reaches_skill_sync_through_the_split(self):
        root = Path(tempfile.mkdtemp()).resolve()
        used = []
        fake = type('Skills', (), {'used': staticmethod(lambda hub, name: used.append((hub, name)))})
        with patch.object(aihub, 'root_at', return_value=root), patch.object(aihub, 'remember_folder'), \
                patch.object(aihub, 'report_status'), patch.object(aihub, 'skills_module', return_value=fake):
            aihub.hook('claude-tool', {'cwd': str(root), 'tool_name': 'Skill', 'tool_input': {'skill': 'gamma'}})   # agents.py, through the program
            aihub.hook('claude-tool', {'cwd': str(root), 'tool_name': 'Bash', 'tool_input': {'command': 'ls'}})
        self.assertEqual(used, [(aihub.HERE, 'gamma')])


class FetchPartsTests(unittest.TestCase):
    """fetch_parts writes into a temporary folder, never into the real client."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.here = Path(self.tmp.name).resolve()
        (self.here / 'aihub.py').write_text('X = 1\n'); (self.here / 'aihubclient').mkdir()
        (self.here / 'aihubclient' / 'tasks.py').write_bytes(b'T = 1\n')
        self.config = self.here / 'config.json'; self.config.write_text('{"token": "aih_x"}')
        for p in (patch.object(aihub, 'CONFIG', self.config), contextlib.redirect_stderr(io.StringIO())):
            p.__enter__(); self.addCleanup(p.__exit__, None, None, None)

    def answer(self, client=None, **files):
        return {'client': client or aihub.CLIENT, 'files': files}

    def test_writes_only_the_missing_modules_of_the_same_version(self):
        answer = self.answer(**{'aihubclient/projects.py': hub_file('P = 1\n'), 'aihubclient/tasks.py': hub_file('T = 2\n'),
                                'aihub.py': hub_file('NEW = 1\n'), 'elsewhere/x.py': hub_file('E = 1\n')})
        with patch.object(aihub, 'api', return_value=answer) as api:
            aihub.fetch_parts(self.here)
        self.assertEqual(api.call_args.kwargs['have']['aihubclient/tasks.py'], hashlib.sha256(b'T = 1\n').hexdigest())
        self.assertEqual((self.here / 'aihubclient' / 'projects.py').read_text(), 'P = 1\n')
        self.assertEqual((self.here / 'aihubclient' / 'tasks.py').read_text(), 'T = 1\n')   # what exists is never replaced here
        self.assertEqual((self.here / 'aihub.py').read_text(), 'X = 1\n')                   # nor the program: that is `update`'s job
        self.assertFalse((self.here / 'elsewhere').exists())

    def test_refuses_modules_of_another_version_or_damaged_ones(self):
        with patch.object(aihub, 'api', return_value=self.answer('aihub-0.1', **{'aihubclient/projects.py': hub_file('P = 1\n')})):
            with self.assertRaisesRegex(RuntimeError, 'run aihub.py update'):
                aihub.fetch_parts(self.here)
        bad = {'sha256': '0' * 64, 'text': 'P = 1\n'}
        with patch.object(aihub, 'api', return_value=self.answer(**{'aihubclient/projects.py': bad})):
            with self.assertRaisesRegex(RuntimeError, 'damaged'):
                aihub.fetch_parts(self.here)
        with patch.object(aihub, 'api', return_value=self.answer(**{'aihubclient/projects.py': hub_file('def (\n')})):
            with self.assertRaisesRegex(RuntimeError, 'does not compile'):
                aihub.fetch_parts(self.here)
        self.assertFalse((self.here / 'aihubclient' / 'projects.py').exists())

    def test_a_computer_that_is_not_set_up_is_told_what_to_run(self):
        self.config.write_text('{"url": "https://hub.example.com/ai"}')   # a setup cut off before its key came
        for missing in (False, True):
            if missing: self.config.unlink()
            with patch.object(aihub, 'api') as api, self.assertRaisesRegex(RuntimeError, r'Download the client \(ZIP\)'):
                aihub.fetch_parts(self.here)
            api.assert_not_called()


if __name__ == '__main__':
    unittest.main()
