"""Client updates keep the changes made on this computer (aihub-1.21.0, aihubclient/keep_changes.py): replaced where only the hub changed a
file, kept where only this computer did, merged where both changed different lines, and stopped before writing anything where both changed
the same lines, until --keep-mine or --take-hub answers."""
import contextlib
import hashlib
import io
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub
from aihubclient import keep_changes

OLD = 'A = 1\nB = 2\nC = 3\nD = 4\nE = 5\n'


def hub_file(text):
    return {'sha256': hashlib.sha256(text.encode('utf-8')).hexdigest(), 'text': text}


class KeepChangesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.here = Path(self.tmp.name).resolve()
        (self.here / 'aihub.py').write_text('CLIENT = 1\n'); (self.here / 'modelswitch.py').write_text(OLD)
        self.out = io.StringIO()
        for p in (patch.object(aihub, '__file__', str(self.here / 'aihub.py')), patch.object(aihub, 'CONFIG', self.here / 'config.json'),
                  patch.object(aihub, 'AGENT_CONFIG', self.here / 'agent.json'), patch.object(aihub, 'machine_id', lambda: 'test-machine'),
                  patch.object(aihub.subprocess, 'run')):
            p.start(); self.addCleanup(p.stop)
        redirect = contextlib.redirect_stdout(self.out); redirect.__enter__(); self.addCleanup(redirect.__exit__, None, None, None)
        self.assertEqual(Path(aihub.__file__).resolve().parent, self.here)

    def hub(self, text, **kw):
        """The hub carries modelswitch.py as `text` (aihub.py unchanged)."""
        files = {'aihub.py': {'sha256': hashlib.sha256((self.here / 'aihub.py').read_bytes()).hexdigest()}}
        here = self.here / 'modelswitch.py'
        files['modelswitch.py'] = {'sha256': hashlib.sha256(text.encode()).hexdigest()} if here.is_file() and here.read_text() == text else hub_file(text)
        with patch.object(aihub, 'api', return_value={'client': 'aihub-9.9', 'files': files}):
            return aihub.update(restart=False, **kw)

    def base(self):
        path = self.here / keep_changes.BASE_DIR / 'modelswitch.py'
        return path.read_text() if path.is_file() else None

    def mine(self):
        return (self.here / 'modelswitch.py').read_text()

    def test_without_a_record_the_first_update_replaces_as_before_and_records_the_base(self):
        (self.here / 'modelswitch.py').write_text(OLD + 'MINE = 1\n')
        self.assertTrue(self.hub(OLD.replace('E = 5', 'E = 50')))
        self.assertEqual((self.mine(), self.base()), (OLD.replace('E = 5', 'E = 50'), OLD.replace('E = 5', 'E = 50')))
        self.assertEqual((self.here / 'modelswitch.py.bak').read_text(), OLD + 'MINE = 1\n')   # still kept, as before

    def test_an_up_to_date_client_records_the_base_once(self):
        self.assertFalse(self.hub(OLD)); self.assertEqual(self.base(), OLD)

    def test_a_change_made_only_here_is_kept(self):
        self.hub(OLD); (self.here / 'modelswitch.py').write_text(OLD + 'MINE = 1\n')
        self.assertFalse(self.hub(OLD))
        self.assertEqual(self.mine(), OLD + 'MINE = 1\n'); self.assertIn('kept the changes made here to modelswitch.py', self.out.getvalue())

    def test_changes_on_both_sides_to_different_lines_are_merged(self):
        self.hub(OLD); (self.here / 'modelswitch.py').write_text(OLD.replace('A = 1', 'A = 10') + 'MINE = 1\n')
        self.assertTrue(self.hub(OLD.replace('D = 4', 'D = 40')))
        self.assertEqual(self.mine(), OLD.replace('A = 1', 'A = 10').replace('D = 4', 'D = 40') + 'MINE = 1\n')
        self.assertEqual(self.base(), OLD.replace('D = 4', 'D = 40'))   # the hub's own file, not the merged one
        self.assertIn('merged into modelswitch.py', self.out.getvalue())

    def test_the_same_lines_changed_on_both_sides_stop_the_update_until_answered(self):
        self.hub(OLD); (self.here / 'modelswitch.py').write_text(OLD.replace('C = 3', 'C = 30'))
        theirs = OLD.replace('C = 3', 'C = 300')
        self.assertFalse(self.hub(theirs))
        self.assertEqual(self.mine(), OLD.replace('C = 3', 'C = 30')); self.assertIn('stopped before changing anything', self.out.getvalue())
        self.assertFalse(self.hub(theirs, prefer='mine')); self.assertEqual(self.mine(), OLD.replace('C = 3', 'C = 30'))
        self.assertFalse(self.hub(theirs))   # answered once: the hub's copy is the base now, and only this computer changed it since
        self.assertTrue(self.hub(OLD.replace('C = 3', 'C = 3000'), prefer='hub'))
        self.assertEqual(self.mine(), OLD.replace('C = 3', 'C = 3000'))

    def test_a_merge_that_does_not_compile_is_not_installed(self):
        self.hub(OLD); (self.here / 'modelswitch.py').write_text(OLD.replace('A = 1', 'if True:'))
        self.assertFalse(self.hub(OLD.replace('E = 5', 'E = 50')))
        self.assertIn('does not compile', self.out.getvalue()); self.assertEqual(self.mine(), OLD.replace('A = 1', 'if True:'))

    def test_a_module_added_here_is_never_touched_and_a_rollback_forgets_the_base(self):
        (self.here / 'aihubclient').mkdir(); (self.here / 'aihubclient' / 'mine.py').write_text('X = 1\n')
        self.hub(OLD); self.assertTrue(self.hub(OLD.replace('B = 2', 'B = 20')))
        self.assertEqual((self.here / 'aihubclient' / 'mine.py').read_text(), 'X = 1\n')
        aihub.rollback(restart=False)
        self.assertEqual(self.mine(), OLD); self.assertIsNone(self.base())
        self.assertTrue(self.hub(OLD.replace('B = 2', 'B = 20')))   # the rolled-back file is the hub's old one, not a change made here

    def test_the_command_line_takes_one_answer(self):
        argv = ['aihub.py', '--config', str(self.here / 'config.json'), 'update', '--keep-mine', '--take-hub']
        with patch.object(aihub.sys, 'argv', argv), patch.object(aihub, 'update') as update:
            with self.assertRaisesRegex(SystemExit, 'not both'):
                aihub.main()
        update.assert_not_called()


class MergeTests(unittest.TestCase):
    def test_merge_marks_the_same_lines_changed_differently(self):
        text, places = keep_changes.merge('a\nb\nc\n', 'a\nB\nc\n', 'a\nbb\nc\n')
        self.assertEqual(places, 1); self.assertIn('<<<<<<< yours\nB\n||||||| original\nb\n=======\nbb\n>>>>>>> hub\n', text)
        self.assertEqual(keep_changes.merge('a\nb\nc\n', 'A\nb\nc\n', 'a\nb\nC\n'), ('A\nb\nC\n', 0))


if __name__ == '__main__':
    unittest.main()
