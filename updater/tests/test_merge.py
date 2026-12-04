"""The three-way merge and the per-file plan, without GitHub or Docker."""
import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from updater import install_state, merge, merge3, package
from updater.tests import helpers


class MergeTextTests(unittest.TestCase):
    BASE = 'one\ntwo\nthree\nfour\nfive\n'

    def test_changes_on_different_lines_both_stay(self):
        text, conflicts = merge3.merge(self.BASE, 'ONE\ntwo\nthree\nfour\nfive\n', 'one\ntwo\nthree\nfour\nFIVE\nsix\n')
        self.assertEqual((text, conflicts), ('ONE\ntwo\nthree\nfour\nFIVE\nsix\n', 0))

    def test_the_same_change_on_both_sides_is_not_a_conflict(self):
        both = 'one\nTWO\nthree\nfour\nfive\n'
        self.assertEqual(merge3.merge(self.BASE, both, both), (both, 0))

    def test_different_changes_to_the_same_line_conflict_with_markers(self):
        text, conflicts = merge3.merge(self.BASE, 'one\nmine\nthree\nfour\nfive\n', 'one\ntheirs\nthree\nfour\nfive\n')
        self.assertEqual(conflicts, 1)
        self.assertIn('<<<<<<< yours\nmine\n||||||| original\ntwo\n=======\ntheirs\n>>>>>>> update\n', text)
        self.assertTrue(merge3.has_markers(text))
        self.assertTrue(text.startswith('one\n') and text.endswith('three\nfour\nfive\n'))

    def test_a_last_line_without_newline_keeps_markers_on_their_own_lines(self):
        text, conflicts = merge3.merge('a\nb', 'a\nmine', 'a\ntheirs')
        self.assertEqual(conflicts, 1)
        self.assertIn('\nmine\n||||||| original\nb\n=======\ntheirs\n>>>>>>> update\n', text)

    def test_binary_is_not_text(self):
        self.assertIsNone(merge3.as_text(b'\x00\x01'))
        self.assertIsNone(merge3.as_text(b'\xff\xfe'))
        self.assertEqual(merge3.as_text('é\n'.encode()), 'é\n')


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class PlanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.old = {'same.txt': 'same\n', 'up.txt': 'u1\nu2\nu3\n', 'mine.txt': 'm1\n', 'both.py': 'a = 1\nb = 2\nc = 3\n',
                    'gone.txt': 'old\n', 'deleted_by_me.txt': 'x\n', 'clash.txt': 'one\n'}
        self.root = helpers.make_package(self.tmp / 'root', '1.0.0', 1, self.old)
        installed = package.stage_checked(self.root, {'version': {'version': '1.0.0'}})
        install_state.save(self.root, installed, {'kind': 'release', 'ref': 'v1.0.0'})  # as an earlier update leaves it
        self.state = install_state.load(self.root)
        new = dict(self.old, **{'up.txt': 'u1\nu2\nu3 new\n', 'both.py': 'a = 1\nb = 2\nc = 30\n', 'clash.txt': 'update\n',
                                'added.txt': 'new\n', 'deleted_by_me.txt': 'x\n'})
        del new['gone.txt']
        folder = helpers.make_package(self.tmp / 'new', '1.1.0', 2, new)
        self.staged = package.stage_checked(folder, {'version': {'version': '1.1.0'}})
        (self.root / 'mine.txt').write_text('m1 edited\n')
        (self.root / 'both.py').write_text('a = 10\nb = 2\nc = 3\n')
        (self.root / 'clash.txt').write_text('mine\n')
        (self.root / 'deleted_by_me.txt').unlink()
        (self.root / 'my_feature.py').write_text('print("mine")\n')

    def actions(self, steps):
        return {s['path']: s['action'] for s in steps}

    def test_each_file_gets_the_right_step(self):
        steps = merge.plan(self.root, self.state, self.staged)
        got = self.actions(steps)
        self.assertEqual(got['same.txt'], 'same')
        self.assertEqual(got['up.txt'], 'take')
        self.assertEqual(got['mine.txt'], 'keep')
        self.assertEqual(got['both.py'], 'merged')
        self.assertEqual(got['gone.txt'], 'remove')
        self.assertEqual(got['deleted_by_me.txt'], 'keep')
        self.assertEqual(got['added.txt'], 'add')
        self.assertEqual(got['clash.txt'], 'conflict')
        self.assertNotIn('my_feature.py', got)
        merged = next(s for s in steps if s['path'] == 'both.py')['data'].decode()
        self.assertEqual(merged, 'a = 10\nb = 2\nc = 30\n')

    def test_install_writes_only_the_planned_files(self):
        steps = merge.plan(self.root, self.state, self.staged)
        merge.decide(steps, {'clash.txt': 'mine'})
        merge.install(self.root, self.staged, steps, lambda src, dest: dest.write_bytes(Path(src).read_bytes()))
        self.assertEqual((self.root / 'up.txt').read_text(), 'u1\nu2\nu3 new\n')
        self.assertEqual((self.root / 'mine.txt').read_text(), 'm1 edited\n')
        self.assertEqual((self.root / 'both.py').read_text(), 'a = 10\nb = 2\nc = 30\n')
        self.assertEqual((self.root / 'clash.txt').read_text(), 'mine\n')
        self.assertEqual((self.root / 'my_feature.py').read_text(), 'print("mine")\n')
        self.assertFalse((self.root / 'gone.txt').exists())
        self.assertFalse((self.root / 'deleted_by_me.txt').exists())
        self.assertTrue((self.root / 'added.txt').exists())

    def test_a_merge_that_breaks_python_is_a_conflict(self):
        (self.root / 'both.py').write_text('a = 1\nif True:\nb = 2\nc = 3\n')
        steps = merge.plan(self.root, self.state, self.staged)
        step = next(s for s in steps if s['path'] == 'both.py')
        self.assertEqual((step['action'], step['reason']), ('conflict', 'broken-merge'))

    def test_a_file_edited_before_records_were_kept_has_no_known_original(self):
        install_state.write(self.root, dict(self.state, files={}))
        shutil.rmtree(self.root / 'backups')
        (self.root / 'up.txt').write_text('changed long ago\n')
        seeded = install_state.current(self.root)
        self.assertTrue(seeded['seeded'])
        steps = {s['path']: s for s in merge.plan(self.root, seeded, self.staged)}
        self.assertEqual((steps['up.txt']['action'], steps['up.txt']['reason']), ('conflict', 'no-base'))
        self.assertEqual(steps['same.txt']['action'], 'same')
        self.assertEqual(steps['gone.txt']['action'], 'remove')

    def test_choices_settle_conflicts(self):
        steps = merge.plan(self.root, self.state, self.staged)
        self.assertEqual([s['path'] for s in merge.decide(steps, {})], ['clash.txt'])
        self.assertEqual(merge.decide(steps, {'clash.txt': 'theirs'}), [])
        self.assertEqual(self.actions(steps)['clash.txt'], 'take')
        self.assertEqual(merge.summary(steps)['conflicts'], 0)


if __name__ == '__main__':
    unittest.main()
