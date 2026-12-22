"""What a second review of client aihub-1.90.0 found: one stale answer taken for a restored hub, a receiver on newer code than the program put back
under it, a pull cut off half way that blocked every later one, and Windows' read-only files."""
import contextlib
import io
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from folder_hub import aihub, sha  # noqa: E402
from test_folder_sync import Folders, files, write  # noqa: E402
from test_receiver_reliability import Base as Receiver, Proc  # noqa: E402
from aihubclient import receiver_jobs as jobs, receiver_outbox as outbox, sync_conflicts, sync_rules  # noqa: E402
from aihubclient.sync_conflicts import SyncConflict  # noqa: E402


class Killed(BaseException):
    pass


class Base(Folders):
    def state(self, root): return aihub.load(root / '.aihub' / 'state.json')

    def pulled(self, **data):
        root = self.folder('a'); self.hub.save({n: d.encode() for n, d in data.items()})
        with self.hub.connected(): aihub.pull(root)
        return root


class StaleAnswerTests(Base):
    """The hub answers the first question about the project as it was a moment ago."""
    def stale(self, answers):
        real = self.hub.api_opt; asked = []

        def api_opt(op, optional, **kw):
            asked.append(kw.get('revision')); got = real(op, optional, **kw)
            return answers.pop(0) if answers else got
        return asked, mock.patch.object(self.hub, 'api_opt', api_opt)

    def test_one_stale_answer_stops_nothing_and_the_newer_one_is_used(self):
        for how in ('pull', 'sync', 'push'):
            for what in ('an older revision', 'other files under the same number'):
                with self.subTest(how, what=what):
                    self.setUp(); root = self.pulled(x='1'); old = self.hub.get(); self.hub.save({'x': b'2'})
                    with self.hub.connected(): aihub.pull(root)
                    self.hub.save({'x': b'3'})
                    if what.startswith('other'): old = {**self.hub.get(2), 'revision': 2, 'manifest': {'x': sha(b'?')}}
                    if how == 'push': write(root, 'y', b'mine')
                    asked, wrong = self.stale([old])
                    with wrong, self.hub.connected(), mock.patch.object(sync_rules.time, 'sleep') as slept:
                        if how == 'push': aihub.push_merging(root, 'y')
                        else: getattr(aihub, how)(root)
                    self.assertEqual(slept.call_count, 1)
                    self.assertEqual(files(root), {'x': b'3', **({'y': b'mine'} if how == 'push' else {})})

    def test_a_restored_hub_still_stops_it(self):
        root = self.pulled(x='1'); self.hub.save({'x': b'2'})
        with self.hub.connected(): aihub.pull(root)
        self.hub.revs.pop(); asked, same = self.stale([])
        with same, self.hub.connected(), self.assertRaisesRegex(sync_rules.HubRestored, 'at revision 1, but this folder already had revision 2'): aihub.pull(root)
        self.assertEqual(asked, [None, None]); self.assertEqual(files(root), {'x': b'2'})


class CutOffTests(Base):
    """The process dies while a pull or sync puts files on disk (its `os` calls stop at the k-th)."""
    def cut(self, root, fn, k):
        """Run `fn`; True when it was stopped at its k-th change of the disk."""
        n = [0]; real = {name: getattr(os, name) for name in ('replace', 'unlink', 'rmdir', 'mkdir')}

        def count(name):
            def call(*a, **kw):
                n[0] += 1
                if n[0] >= k: raise Killed()   # and nothing after it either, the clean-up of a `finally` included
                return real[name](*a, **kw)
            return call
        with self.hub.connected(), mock.patch.multiple(os, **{name: count(name) for name in real}):
            try: fn(root)
            except (Killed, OSError, SyncConflict): pass
        (root / '.aihub' / 'sync.lock').unlink(missing_ok=True)
        return n[0] >= k

    def every_point(self, first, then, more=lambda root: None):
        """Stop `first` at each of its changes, save one more revision on the hub, then `then`. Yields each folder after that."""
        k = 0; two = {'a.txt': b'two a\n', 'b.txt': b'two b\n', 'new.txt': b'two\n', 'd': b'a file now\n'}; three = {'a.txt': b'three a\n', 'b.txt': b'three b\n', 'gone.txt': b'back\n'}
        while True:
            k += 1; self.setUp(); root = self.pulled(**{'a.txt': 'one a\n', 'b.txt': 'one b\n', 'gone.txt': 'one\n', 'd/x': 'x'})
            more(root); self.hub.save(two, ['gone.txt', 'd/x'])
            if not self.cut(root, getattr(aihub, first), k): break
            self.hub.save(three, ['new.txt'])
            with self.hub.connected(), contextlib.suppress(SyncConflict): getattr(aihub, then)(root)
            yield k, root
        self.assertGreater(k, 8)

    def test_a_pull_cut_off_anywhere_does_not_stop_the_next_revision(self):
        for first, then in (('pull', 'pull'), ('pull', 'sync'), ('sync', 'pull')):
            for k, root in self.every_point(first, then):
                with self.subTest(first=first, then=then, k=k):
                    self.assertEqual(files(root), {'a.txt': b'three a\n', 'b.txt': b'three b\n', 'gone.txt': b'back\n', 'd': b'a file now\n'})
                    self.assertFalse((root / '.aihub' / 'writing.json').exists()); self.assertFalse(self.state(root).get('conflicts'))

    def test_a_sync_cut_off_keeps_this_folders_own_work(self):
        for k, root in self.every_point('sync', 'sync', lambda root: (write(root, 'a.txt', b'one a\nmine\n'), write(root, 'mine.txt', b'm'))):
            with self.subTest(k=k):
                got = files(root); held = self.state(root).get('conflicts') or {}
                self.assertIn(b'mine\n', got['a.txt']); self.assertEqual(got['mine.txt'], b'm'); self.assertLessEqual(set(held), {'a.txt'})

    def half(self):
        root = self.pulled(a='1', b='1'); self.hub.save({'a': b'2', 'b': b'2'}); real = os.replace

        def replace(src, dst, **kw):
            if Path(dst).name == 'b': raise Killed()
            return real(src, dst, **kw)
        with self.hub.connected(), mock.patch.object(os, 'replace', replace), self.assertRaises(Killed): aihub.pull(root)
        self.assertEqual(files(root), {'a': b'2', 'b': b'1'}); self.hub.save({'a': b'3', 'b': b'3'})
        return root

    def test_cut_off_twice(self):
        root = self.half(); real = os.replace

        def replace(src, dst, **kw):
            if Path(dst).name == 'a': raise Killed()
            return real(src, dst, **kw)
        with self.hub.connected(), mock.patch.object(os, 'replace', replace), self.assertRaises(Killed): aihub.pull(root)
        self.hub.save({'a': b'4', 'b': b'4'})   # `a` is still as the first of the two left it
        with self.hub.connected(): aihub.pull(root)
        self.assertEqual(files(root), {'a': b'4', 'b': b'4'})

    def test_a_real_edit_after_it_still_stops_the_pull(self):
        for name, data in (('a', b'mine'), ('b', b'mine'), ('a', None)):
            with self.subTest(name, data=data):
                self.setUp(); root = self.half()
                if data is None: (root / name).unlink()
                else: write(root, name, data)
                before = files(root)
                with self.hub.connected(), self.assertRaisesRegex(RuntimeError, 'Local edits would be overwritten: ' + name + '$'): aihub.pull(root)
                self.assertEqual(files(root), before)
                if data:
                    with self.hub.connected(), contextlib.suppress(SyncConflict): aihub.sync(root)
                    self.assertEqual(files(root)[name], b'mine')

    def test_the_record_counts_only_for_the_revision_it_was_made_on(self):
        root = self.half(); s = self.state(root); s['revision'] = 2; s.pop('hub'); s['manifest'] = {'a': sha(b'x'), 'b': sha(b'1')}; aihub.save(root / '.aihub' / 'state.json', s)
        with self.hub.connected(), self.assertRaisesRegex(RuntimeError, 'overwritten: a$'): aihub.pull(root)


class WindowsFileTests(Base):
    """Windows refuses to replace or delete a read-only file (simulated)."""
    @contextlib.contextmanager
    def windows(self, held=()):
        real = os.replace, os.unlink

        def check(p, dir_fd=None):
            p = os.path.join(f'/proc/self/fd/{dir_fd}', p) if dir_fd is not None else p
            if os.path.exists(p) and (not os.stat(p).st_mode & 0o200 or os.path.basename(p) in held): raise PermissionError(13, 'Access is denied', str(p))

        def replace(a, b, **kw): check(b); return real[0](a, b, **kw)

        def unlink(p, *, dir_fd=None): check(p, dir_fd); return real[1](p, dir_fd=dir_fd)
        with mock.patch.multiple(os, replace=replace, unlink=unlink), self.hub.connected(): yield

    def mode(self, p): return stat.S_IMODE(p.stat().st_mode)

    def test_a_read_only_file_is_replaced_deleted_and_stays_read_only(self):
        for how in ('pull', 'sync'):
            with self.subTest(how):
                self.setUp(); root = self.pulled(a='1', b='1', c='1')
                for n in 'abc': os.chmod(root / n, 0o444)
                self.hub.save({'a': b'2'}, ['b'])
                with self.windows(): getattr(aihub, how)(root)
                self.assertEqual(files(root), {'a': b'2', 'c': b'1'}); self.assertEqual([self.mode(root / n) for n in 'ac'], [0o444, 0o444])
                self.assertFalse((root / '.aihub' / 'staging').exists())

    def test_a_file_that_cannot_be_replaced_is_named_and_the_next_pull_works(self):
        root = self.pulled(a='1', b='1', c='1'); os.chmod(root / 'b', 0o444); self.hub.save({'a': b'2', 'b': b'2', 'c': b'2'})
        with self.windows(held=('b',)), self.assertRaisesRegex(RuntimeError, r'Cannot write b \(Access is denied\)'): aihub.pull(root)
        self.assertEqual((root / 'b').read_bytes(), b'1'); self.assertEqual(self.mode(root / 'b'), 0o444); self.hub.save({'a': b'3'})
        with self.windows(): aihub.pull(root)
        self.assertEqual(files(root), {'a': b'3', 'b': b'2', 'c': b'2'}); self.assertEqual(self.mode(root / 'b'), 0o444)

    def test_staging_left_by_an_older_client_is_no_obstacle(self):
        root = self.pulled(a='1'); left = root / '.aihub' / 'staging'; left.mkdir()
        for n in ('0', 'open'): (left / n).write_bytes(b'old'); os.chmod(left / n, 0o444)
        self.hub.save({'a': b'2'})
        with self.windows(held=('open',)): aihub.pull(root)   # one that another program holds open cannot go at all
        self.assertEqual(files(root), {'a': b'2'})


class OlderProgramTests(Receiver):
    """`update --rollback` and `--pin` under a running receiver."""
    def setUp(self):
        super().setUp(); self.here = self.home / 'client'; self.here.mkdir(); (self.here / 'aihub.py').write_text("CLIENT='aihub-1.90.0'\n")
        for v in ('1.89.0', '1.91.0'):
            d = self.here / '.client-versions' / f'aihub-{v}'; d.mkdir(parents=True); (d / 'aihub.py').write_text(f"CLIENT='aihub-{v}'\n")
        self.patch('__file__', str(self.here / 'aihub.py')); self.conf(); self.ran = []; self.patch('machine_id', lambda: 'm'); self.patch('api', mock.Mock(return_value={}))
        self.enter(mock.patch.object(aihub.subprocess, 'run', lambda argv, **kw: self.ran.append((argv, aihub.client_pin(), aihub.installed_version(self.here))) if argv[-1] in ('enroll', 'aihub-agent.service') else None))
        self.enter(mock.patch.object(aihub.sys, 'platform', 'linux')); self.enter(mock.patch.object(aihub.shutil, 'which', return_value='/usr/bin/systemctl'))
        self.out = self.enter(contextlib.redirect_stdout(io.StringIO()))

    def enter(self, cm): self.addCleanup(cm.__exit__, None, None, None); return cm.__enter__()   # enterContext is Python 3.11

    def test_both_restart_the_receiver_as_an_update_does_once_the_pin_is_set(self):
        for go, pin in ((lambda: aihub.pin_client('aihub-1.89.0'), 'aihub-1.89.0'), (lambda: aihub.rollback('aihub-1.89.0'), '')):
            self.conf(); (self.here / 'aihub.py').write_text("CLIENT='aihub-1.90.0'\n"); self.ran.clear(); go()
            self.assertEqual([a[-1] for a, _, _ in self.ran], ['enroll', 'aihub-agent.service'])
            self.assertEqual({(p, v) for _, p, v in self.ran}, {(pin, 'aihub-1.89.0')})   # the receiver that starts must find both
        self.ran.clear(); aihub.pin_client(); self.assertEqual(self.ran, [])   # the version already here: nothing to restart

    def test_waiting_and_ignored_files_are_pointed_out_when_going_back(self):
        a, b = self.folder('one'), self.folder('two'); aihub.remember_folder(a)
        aihub.save(a / '.aihub' / 'state.json', {'project': 'one', 'revision': 1, 'manifest': {}, 'conflicts': {'x': {}}})
        aihub.save(b / '.aihub' / 'state.json', {'project': 'two', 'revision': 1, 'manifest': {}, 'ignored': {'local.db': ''}})
        self.folder('three'); aihub.rollback('aihub-1.89.0'); said = [line for line in self.out.getvalue().splitlines() if line.startswith('Warning')]
        self.assertEqual(len(said), 1); self.assertIn(str(a), said[0]); self.assertIn(str(b), said[0]); self.assertNotIn('three', said[0])
        self.out.truncate(0); aihub.rollback('aihub-1.91.0'); self.assertNotIn('Warning', self.out.getvalue())   # forward again
        for r in (a, b): aihub.save(r / '.aihub' / 'state.json', {'project': 'one', 'revision': 1, 'manifest': {}, 'ignored': {}, 'conflicts': {}})
        aihub.pin_client('aihub-1.89.0'); self.assertNotIn('Warning', self.out.getvalue())

    def test_a_job_the_program_on_disk_does_not_know_is_done_by_the_receiver_itself(self):
        started = []; self.patch('receiver_spawn', lambda argv: started.append(argv[-1]) or Proc(2)); task = {'id': 'd1', 'kind': 'run', 'name': 'n', 'project': 'p', 'revision': 1}
        jobs.add(aihub.HERE, task, 'k'); jobs.add(aihub.HERE, {**task, 'id': 'd2'}, 'k'); sent = []
        with mock.patch.object(aihub, 'handle_task', return_value=('done', 'live')) as handle, mock.patch.object(aihub, 'api', side_effect=lambda op, **kw: sent.append((op, kw['task_id'], kw['status']))):
            for _ in range(4): here = jobs.tick(aihub.HERE)
        self.assertEqual([c.args[0]['id'] for c in handle.call_args_list], ['d1', 'd2']); self.assertEqual(sent, [('tasks_report', 'd1', 'done'), ('tasks_report', 'd2', 'done')])
        self.assertEqual((here, started, jobs.listed(aihub.HERE)), ([], ['d1', 'd2'], [])); self.assertIsNone(outbox.get(aihub.HERE, 'task', 'd1'))


if __name__ == '__main__':
    unittest.main()
