"""Sync safety without a server: renames on a disk that ignores case, random work on three computers that must lose nothing, .aihubignore
patterns, git's UTF-8 paths, and the folder's lock after a crash. The same faults against a real hub: hub_tests/folder_sync_cases.py."""
import os
import random
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from folder_hub import Hub, aihub, ignoring_case  # noqa: E402
from aihubclient import sync_rules  # noqa: E402
from aihubclient.sync_conflicts import SyncConflict  # noqa: E402


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob('*') if p.is_file() and '.aihub' not in p.relative_to(root).parts}


def write(root, name, data):
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_bytes(data)


class Folders(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.top = Path(temp.name).resolve(); self.hub = Hub()

    def folder(self, name):
        root = self.top / name
        aihub.save(root / '.aihub' / 'state.json', {'project': 'p', 'revision': 0, 'manifest': {}})
        return root


class IgnoringCase(Folders):
    """Windows and macOS: README.md opens Readme.md. (Simulated; a real Windows or macOS disk was not tried.)"""

    def test_the_simulated_disk_ignores_case(self):
        with ignoring_case(self.top):
            write(self.top, 'Docs/Readme.md', b'x')
            self.assertEqual((self.top / 'docs' / 'README.MD').read_bytes(), b'x')
            self.assertEqual([p.name for p in self.top.iterdir()], ['Docs'])

    def renamed(self, fn):
        root = self.folder('b-' + fn)
        self.hub.save({'Readme.md': b'read me', 'Docs/a.txt': b'a', 'keep.txt': b'k'})
        with ignoring_case(self.top), self.hub.connected():
            getattr(aihub, fn)(root)
            self.assertEqual(files(root), {'Readme.md': b'read me', 'Docs/a.txt': b'a', 'keep.txt': b'k'})
            self.hub.save({'README.md': b'read me', 'docs/a.txt': b'a2'}, ['Readme.md', 'Docs/a.txt'])
            getattr(aihub, fn)(root)
            self.assertEqual(files(root), {'README.md': b'read me', 'docs/a.txt': b'a2', 'keep.txt': b'k'})
            aihub.push(root, 'nothing to send')
        self.assertEqual(self.hub.files(), files(root))

    def test_pull_follows_a_rename_of_case_only(self): self.renamed('pull')

    def test_sync_follows_a_rename_of_case_only(self): self.renamed('sync')

    def test_a_folder_that_keeps_other_files_takes_the_new_spelling(self):
        root = self.folder('b')
        self.hub.save({'Docs/a.txt': b'a'})
        with ignoring_case(self.top), self.hub.connected():
            write(root, '.aihubignore', b'*.log\n'); write(root, 'Docs/run.log', b'mine')
            aihub.sync(root)
            self.hub.save({'docs/a.txt': b'a'}, ['Docs/a.txt'])
            aihub.sync(root)
        self.assertEqual({n for n in files(root) if n != '.aihubignore'}, {'docs/a.txt', 'docs/run.log'})

    def test_an_edited_file_is_not_replaced_by_its_new_spelling(self):
        root = self.folder('b')
        self.hub.save({'Readme.md': b'one\n'})
        with ignoring_case(self.top), self.hub.connected():
            aihub.pull(root)
            write(root, 'Readme.md', b'one\nmine\n')
            self.hub.save({'README.md': b'one\n'}, ['Readme.md'])
            with self.assertRaises(SyncConflict): aihub.sync(root)
            self.assertEqual(files(root), {'Readme.md': b'one\nmine\n'})
            aihub.sync(root, 'theirs', None)
            self.assertEqual(files(root), {'README.md': b'one\n'})
            self.assertEqual([p.read_bytes() for p in (root / '.aihub' / 'kept').rglob('*') if p.is_file()], [b'one\nmine\n'])


class RandomWork(Folders):
    """Three computers edit, delete, rename, ignore, push, sync and settle at random. No line anyone wrote may vanish, only a file that waits for
    a choice may stop a save, and settling everything brings every folder and the hub to the same files."""
    NAMES = ['a.txt', 'A.txt', 'd', 'd/x', 'd/y', 'D/x', 'e/f/g', 'e/f', '.aihubignore', 'n/o.txt', 'q']

    def everywhere(self, root):
        return {line for data in [*self.hub.blobs.values(), *(p.read_bytes() for p in root.rglob('*') if p.is_file())] for line in data.splitlines()}

    def step(self, rnd, root, op, count):
        name = rnd.choice(self.NAMES); p = root / name
        if op == 'edit':
            data = rnd.choice([b'd/\n', b'q\n', b'/a.txt\n']) if name == '.aihubignore' else b''.join(b'line %d\n' % (i if rnd.random() < .8 else 100 * count + i) for i in range(6))
            try: write(root, name, data)
            except OSError: pass
        elif op == 'delete' and p.is_file(): p.unlink()
        elif op == 'rename' and p.is_file():
            to = root / rnd.choice(self.NAMES)
            if to.exists() or p in to.parents: return
            try: to.parent.mkdir(parents=True, exist_ok=True); os.rename(p, to)
            except OSError: pass
        elif op in ('push', 'push_merging', 'sync', 'pull', 'mine', 'theirs', 'resolved'):
            before = files(root)
            try:
                if op in ('push', 'push_merging'): getattr(aihub, op)(root, 's')
                elif op in ('sync', 'pull'): getattr(aihub, op)(root)
                else: aihub.sync(root, op, None)
            except SyncConflict: pass
            except RuntimeError as e:
                if op == 'push_merging' or not any(k in str(e) for k in ('Conflict:', 'Local ', 'No file waits', 'has not changed', 'differ')): raise
            gone = {line for data in set(before.values()) - set(files(root).values()) for line in data.splitlines()}
            self.assertLessEqual(gone, self.everywhere(root))

    def work(self, seed, no_case):
        rnd = random.Random(seed); roots = [self.folder(f'{seed}-{no_case}-{i}') for i in range(3)]; self.hub = Hub()
        ops = ['edit'] * 4 + ['delete', 'rename', 'push', 'push', 'push_merging', 'push_merging', 'sync', 'pull', 'mine', 'theirs', 'resolved']
        with ignoring_case(self.top) if no_case else mock.MagicMock(), self.hub.connected():
            for count in range(1, 40): self.step(rnd, rnd.choice(roots), rnd.choice(ops), count)
            for root in roots * 2:
                for _ in range(4):
                    try: aihub.sync(root); aihub.push_merging(root, 's'); break
                    except SyncConflict:
                        try: aihub.sync(root, 'theirs', None)
                        except SyncConflict: pass
                else: self.fail('never settled')
            for root in roots:
                aihub.sync(root); ignored = aihub.load(root / '.aihub' / 'state.json').get('ignored') or {}
                fold = str.casefold if no_case else str
                here = {fold(n): d for n, d in files(root).items()}
                for name, data in self.hub.files().items():
                    if name not in ignored: self.assertEqual(here.get(fold(name)), data, name)

    def test_nothing_is_lost_and_everything_settles(self):
        for no_case in (False, True):
            for seed in (1, 2, 3, 5, 8, 13, 523, 553, 637):
                with self.subTest(seed=seed, no_case=no_case): self.work(seed, no_case)


class Patterns(unittest.TestCase):
    def test_folders_and_the_top_of_the_project(self):
        by = sync_rules.ignored_by
        for pats, yes, no in ((['data/'], ['data/x', 'data/a/b', 'src/data/x'], ['data', 'mydata/x', 'data.txt']),
                              (['/data/'], ['data/x'], ['src/data/x']), (['a/data/'], ['a/data/x'], ['data/x', 'b/a/data/x']),
                              (['/secret.txt'], ['secret.txt'], ['a/secret.txt', 'secret.txt.md']), (['*.cache/'], ['x.cache/y', 'a/x.cache/y'], ['x.cache']),
                              (['data/*', '*.log', 'notes.md'], ['data/x', 'data/a/b', 'x.log', 'a/x.log', 'notes.md'], ['src/data/x', 'a/notes.md']),   # as before
                              (['/', '#x', ''], [], ['a', 'x'])):
            for n in yes: self.assertTrue(by(sync_rules.patterns('\n'.join(pats)), n), (pats, n))
            for n in no: self.assertFalse(by(sync_rules.patterns('\n'.join(pats)), n), (pats, n))

    def test_the_file_is_read_as_utf8_whatever_the_code_page(self):
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / '.aihubignore').write_bytes('\ufeffübung/\r\n'.encode('utf-8'))
            self.assertEqual(sync_rules.read_patterns(Path(temp) / '.aihubignore'), ['übung/'])


class Git(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve() / 'Jürgen'; self.root.mkdir()
        subprocess.run(['git', 'init', '-q'], cwd=self.root, check=True)

    def test_paths_from_git_are_utf8_where_python_would_guess_a_code_page(self):
        real = subprocess.check_output

        def windows(*a, **k):   # what text=True does on Windows before Python 3.15
            if k.get('text') and not k.get('encoding'): k['encoding'] = 'cp1252'
            return real(*a, **k)
        write(self.root, 'größe.txt', b'x')
        with mock.patch.object(subprocess, 'check_output', windows): self.assertEqual(set(aihub.scan(self.root)), {'größe.txt'})

    @unittest.skipIf(sys.platform in ('win32', 'darwin'), 'the file system takes only valid names')
    def test_a_name_that_is_not_text_is_left_out_not_fatal(self):
        with open(os.path.join(os.fsencode(self.root), b'caf\xe9.txt'), 'wb') as f: f.write(b'x')
        write(self.root, 'ok.txt', b'x')
        for git in (True, False):
            if not git: (self.root / '.git').rename(self.root.parent / 'git')
            left = {}
            self.assertEqual(set(aihub.scan(self.root, False, left)), {'ok.txt'}); self.assertEqual(list(left.values()), ['its name is not UTF-8'])

    def test_files_git_ignores_are_known_also_when_they_are_not_here(self):
        write(self.root, '.gitignore', b'data/\n*.log\n'); write(self.root, 'kept.log', b'x')
        subprocess.run(['git', 'add', '-f', 'kept.log'], cwd=self.root, check=True)
        names = {'data/x', 'a.log', 'kept.log', 'app.py'}
        self.assertEqual(sync_rules.left_here(aihub.HERE, self.root, names), {'data/x', 'a.log'})   # kept.log: tracked although ignored
        (self.root / '.git').rename(self.root.parent / 'git')
        self.assertEqual(sync_rules.left_here(aihub.HERE, self.root, names), {'kept.log'})   # without git, .gitignore counts for what is here (test_gitignore.py)


class Locks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.root = Path(temp.name); (self.root / '.aihub').mkdir(); self.lock = self.root / '.aihub' / 'sync.lock'
        quiet = mock.patch.object(aihub, 'log'); quiet.start(); self.addCleanup(quiet.stop)

    def busy(self):
        try:
            with aihub.Lock(self.root): return False
        except aihub.SyncBusy: return True

    def test_a_held_lock_is_never_taken_and_older_clients_can_read_it(self):
        with aihub.Lock(self.root):
            self.assertEqual(int(self.lock.read_text()), os.getpid()); self.assertTrue(self.busy())
        self.assertFalse(self.busy()); self.assertEqual(list((self.root / '.aihub').iterdir()), [])

    def test_a_number_used_again_after_a_crash_does_not_hold_the_folder(self):
        self.lock.write_text(str(os.getpid())); made = self.lock.stat()   # this process stands for one that got the number later
        aihub.save(self.lock.with_name('sync.lock.owner'), {'pid': os.getpid(), 'start': 'an earlier boot:123', 'lock': [made.st_ino, made.st_mtime_ns]})
        self.assertFalse(self.busy())

    def test_an_older_clients_lock_is_judged_by_its_age(self):
        self.lock.write_text(str(os.getpid())); self.assertTrue(self.busy())   # made after this process started
        old = time.time() - 30 * 86400; os.utime(self.lock, (old, old)); self.assertFalse(self.busy())   # made long before it

    def test_a_system_that_says_nothing_about_processes_keeps_the_old_rule(self):
        self.lock.write_text(str(os.getpid())); old = time.time() - 30 * 86400; os.utime(self.lock, (old, old))
        with mock.patch.object(aihub, 'process_start', return_value=''), mock.patch.object(aihub, 'process_age', return_value=None):
            self.assertTrue(self.busy())
            with mock.patch.object(aihub, 'pid_alive', return_value=False): self.assertFalse(self.busy())


if __name__ == '__main__':
    unittest.main()
