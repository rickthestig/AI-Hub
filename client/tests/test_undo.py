"""Undo on this computer (client aihub-1.98.0, aihubclient/undo.py and undo_back.py, docs/undo-on-a-computer.md): moments of a project folder are kept
before agents work, cheaply, whole or not at all, under a cap; files come back as they were, never through a link, never over something that was not kept;
and no name and no content ever leaves the computer."""
import contextlib
import errno
import io
import json
import os
import random
import shutil
import signal
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1])); sys.path.insert(0, str(Path(__file__).resolve().parent))
import aihub
from aihubclient import receiver, receiver_jobs, sync_rules, undo, undo_back
from folder_hub import Hub, ignoring_case

CLIENT = Path(__file__).resolve().parents[1]
POSIX = unittest.skipIf(os.name == 'nt', 'links, rights and odd names as POSIX has them')


class Base(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.top = Path(temp.name).resolve(); self.root = self.top / 'work' / 'shop'; self.calls, self.logged, self.spawned, self.answers = [], [], [], {}
        for name, value in (('CONFIG', self.top / 'cfg' / 'config.json'), ('AGENT_CONFIG', self.top / 'cfg' / 'agent.json'), ('api', self.api), ('log', lambda *a: self.logged.append(' '.join(map(str, a)))),
                            ('receiver_spawn', lambda argv: self.spawned.append(argv))):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        p = patch.object(undo, 'low', lambda place: self.low); p.start(); self.addCleanup(p.stop); self.low = False   # the disk of the machine that runs this may be full
        p = patch.object(undo, 'FRESH', 0); p.start(); self.addCleanup(p.stop)
        aihub.save(aihub.CONFIG, dict(url='https://hub.test', token='aih_x'))
        aihub.save(self.root / '.aihub' / 'state.json', dict(project='shop-1', revision=0, manifest={}))

    def api(self, op, _retries=True, _timeout=60, **args):
        self.calls.append((op, args))
        got = self.answers.get(op)
        if got is None: raise RuntimeError('Unknown operation: ' + op)
        return got

    def put(self, name, data=b'x', mode=None):
        p = self.root / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data if isinstance(data, bytes) else data.encode())
        if mode is not None: p.chmod(mode)
        return p

    def keep(self, why='prompt', budget=None, **kw): return undo.keep(aihub.HERE, self.root, 'claude', why, budget, **kw)

    def tree(self, root=None):
        root = root or self.root; out = {}
        for folder, dirs, files in os.walk(root):
            for f in files + [d for d in dirs if os.path.islink(os.path.join(folder, d))]:
                p = os.path.join(folder, f); rel = os.path.relpath(p, root)
                if not rel.startswith('.aihub' + os.sep): out[rel] = ('->', os.readlink(p)) if os.path.islink(p) else (stat.S_IMODE(os.lstat(p).st_mode), Path(p).read_bytes())
        return out

    def db(self):
        db = undo.connect(aihub.HERE); self.addCleanup(db.close); return db

    def moments(self): return self.db().execute('SELECT n,state,missed,unkept,why FROM moments ORDER BY n').fetchall()

    def back(self, n, **kw): return undo_back.in_place(aihub.HERE, self.root, n, **kw)

    def main(self, *argv, cwd=None):
        out = io.StringIO(); was = os.getcwd(); os.chdir(cwd or self.root)
        try:
            with contextlib.redirect_stdout(out): undo_back.main(aihub.HERE, list(argv))
        finally: os.chdir(was)
        return out.getvalue()

    def whole(self):
        """Every content a moment names is there and is what its name says; nothing else is, and nothing waits to go."""
        import hashlib
        db = self.db(); named = {r[0] for r in db.execute("SELECT DISTINCT hash FROM files WHERE kind='f'")}; have = {p.name: p for p in (undo.box(aihub.HERE) / 'objects').rglob('*') if p.is_file()}
        self.assertEqual(named, set(have)); self.assertEqual(named, {r[0] for r in db.execute('SELECT hash FROM contents')})
        for h, p in have.items(): self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), h)
        self.assertEqual(db.execute('SELECT count(*) FROM dead').fetchone()[0], 0)


class KeepTests(Base):
    def test_what_an_agent_wiped_comes_back(self):
        self.put('src/app.py', 'one\n'); self.put('.env', 'KEY=1\n', 0o600); self.put('run.sh', '#!/bin/sh\n', 0o755); before = self.tree()
        self.assertEqual(self.keep(), dict(n=1, state='whole', same=False))
        self.put('src/app.py', 'two\n'); (self.root / '.env').unlink(); (self.root / 'run.sh').unlink(); self.put('new.txt', 'n')
        got = self.back(1); self.assertEqual((got['change'], got['back'], got['new'], got['left'], got['before']), (1, 2, 1, {}, 2))
        self.assertEqual(self.tree(), {**before, 'new.txt': self.tree()['new.txt']})
        got = self.back(2); self.assertEqual((got['change'], got['back']), (1, 0)); self.assertEqual((self.root / 'src/app.py').read_text(), 'two\n')   # an undo can be undone
        self.assertTrue((self.root / '.env').exists())   # files made since stay
        self.back(2, exact=True); self.assertFalse((self.root / '.env').exists()); self.assertEqual(self.tree()['src/app.py'][1], b'two\n'); self.whole()

    def test_only_what_changed_is_read_and_written_down(self):
        for i in range(300): self.put(f'd{i % 7}/f{i}.txt', f'{i}')
        self.keep(); time.sleep(0.01); self.put('d1/f1.txt', 'other'); os.unlink(self.root / 'd2/f2.txt')
        with patch.object(undo, 'read', side_effect=undo.read) as read: self.assertEqual(self.keep()['n'], 2)
        self.assertEqual(read.call_count, 1); self.assertEqual(self.db().execute('SELECT count(*) FROM files WHERE since=2').fetchone()[0], 1)
        self.assertEqual(self.keep(), dict(n=2, state='whole', same=True)); self.assertEqual(len(self.moments()), 2)   # nothing changed: no moment of its own
        os.utime(self.root / 'd1/f1.txt'); self.assertTrue(self.keep()['same'])   # touched, and the same
        with patch.object(undo, 'read', side_effect=undo.read) as read: self.keep()
        self.assertEqual(read.call_count, 0)

    def test_a_change_within_the_clocks_step_is_seen(self):
        p = self.put('a', 'one'); st = p.stat()
        with patch.object(undo, 'FRESH', 2): self.keep()
        p.write_text('two'); os.utime(p, ns=(st.st_atime_ns, st.st_mtime_ns))
        with patch.object(undo, 'sig', lambda s: str(s.st_size)): self.assertEqual(self.keep()['n'], 2)   # a disk whose times say nothing

    @POSIX
    def test_what_is_kept_and_what_is_not(self):
        for n in ('.git/config', '.aihub/x', 'node_modules/a.js', 'env/pyvenv.cfg', 'env/lib/a.py', 'cache/CACHEDIR.TAG', 'cache/x', 'pkg/package.json', 'pkg/dist/out.js', 'pkg/build/x', '.ssh/id', 'sub/.git/x', 'net/a.csproj', 'net/bin/x', 'x/__pycache__/a.pyc'): self.put(n)
        for n in ('build/mine.txt', 'dist/hand.txt', 'bin/tool', 'ignored.log', '.env.local'): self.put(n)
        self.put('.gitignore', 'ignored.log\n'); (self.top / 'outside').mkdir(); (self.top / 'outside/secret').write_text('s'); os.symlink(self.top / 'outside', self.root / 'way-out'); os.symlink('nowhere', self.root / 'dead-link'); os.mkfifo(self.root / 'pipe')
        self.put('big.bin').write_bytes(b''); os.truncate(self.root / 'big.bin', undo.LARGE + 1); self.keep()
        rows = undo.rows_at(self.db(), 1, 1); self.assertEqual({n for n, r in rows.items() if r.kind == 'f'}, {'build/mine.txt', 'dist/hand.txt', 'bin/tool', 'ignored.log', '.env.local', '.gitignore', 'pkg/package.json', 'net/a.csproj'})
        self.assertEqual({n: r.kind for n, r in rows.items() if r.kind != 'f'}, {'way-out': 'l', 'dead-link': 'l', 'big.bin': 'x'}); self.assertEqual(self.moments()[0][3], 1)
        for n in ('way-out', 'dead-link'): os.unlink(self.root / n)
        self.back(1); self.assertEqual(os.readlink(self.root / 'way-out'), str(self.top / 'outside')); self.assertTrue(os.path.islink(self.root / 'dead-link')); self.assertEqual((self.top / 'outside/secret').read_text(), 's')

    @POSIX
    def test_only_this_user_reads_the_copies(self):
        was = os.umask(0); self.addCleanup(os.umask, was); self.put('.env', 'K=1'); self.keep(); self.put('.env', 'K=2'); self.keep()
        for folder, dirs, files in os.walk(undo.box(aihub.HERE)):
            self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700, folder)
            for f in files: self.assertEqual(stat.S_IMODE(os.stat(os.path.join(folder, f)).st_mode) & 0o077 if f not in ('CACHEDIR.TAG',) else 0, 0, f)

    @POSIX
    def test_odd_names_and_an_unreadable_file(self):
        odd = ['a\nb.txt', 'caf\u00e9', os.fsdecode(b'\xff\xfe-not-utf8'), ' lead', 'tab\t', '-rf', 'quote\'"', os.fsdecode(b'd\xe9/x')]
        for n in odd: self.put(n, n.encode('utf-8', 'surrogateescape'))
        before = self.tree(); self.keep(); shutil.rmtree(self.root / os.fsdecode(b'd\xe9'))
        for n in odd[:-1]: os.unlink(self.root / n)
        text = self.main('show', '1'); self.assertIn('deleted  a\\nb.txt', text); text.encode('utf-8'); self.back(1); self.assertEqual(self.tree(), before)
        real = undo.read
        def deny(path):
            if path.endswith('locked'): raise PermissionError(errno.EACCES, 'no')
            return real(path)
        self.put('locked', '1'); self.keep(); self.put('locked', '22')
        with patch.object(undo, 'read', deny):
            got = self.keep(); self.assertEqual(got['state'], 'part'); n = got['n']
            self.assertEqual(undo_back.look_first(aihub.HERE, self.root, 1)[1].write, []); got = self.back(n)
        self.assertIn('locked', got['left']); self.assertEqual((self.root / 'locked').read_text(), '22')   # what could not be kept is not written over

    def test_a_file_that_changes_while_it_is_read(self):
        p = self.put('live.db', 'a' * 100); self.put('calm', 'c'); real = os.fstat; n = [0]
        def busy(fd):
            st = real(fd)
            if stat.S_ISREG(st.st_mode) and st.st_ino == p.stat().st_ino:
                n[0] += 1
                with open(p, 'ab') as f: f.write(b'z')
                os.utime(p, (1000 + n[0], 1000 + n[0]))
            return st
        with patch.object(undo.os, 'fstat', busy): got = self.keep()
        self.assertEqual(got['state'], 'part'); self.assertEqual(self.moments()[0][:3], (1, 'part', 1)); self.assertEqual(undo.rows_at(self.db(), 1, 1)['live.db'].note, 'torn')
        self.assertEqual(self.keep()['state'], 'whole'); self.assertEqual(undo.rows_at(self.db(), 1, 2)['live.db'].note, '')

    def test_off_a_full_disk_and_a_computer_that_is_not_set_up(self):
        self.put('a'); aihub.save(aihub.AGENT_CONFIG, dict(projects={}, undo=False)); self.assertIsNone(self.keep()); self.assertFalse(undo.box(aihub.HERE).exists())
        aihub.AGENT_CONFIG.write_text('{broken'); self.assertIsNone(self.keep())
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, undo=dict(days=3, gb=0.5))); self.assertEqual(undo.settings(aihub.HERE), dict(on=True, days=3, gb=0.5)); self.low = True; self.assertIsNone(self.keep())
        for bad in (dict(days=0, gb=-1), dict(days='7', gb=True), dict(days=float('inf')), 'yes', 5): aihub.save(aihub.AGENT_CONFIG, dict(projects={}, undo=bad)); self.assertEqual(undo.settings(aihub.HERE), dict(on=True, days=7, gb=2))
        self.low = False; aihub.CONFIG.unlink(); self.assertIsNone(self.keep()); self.assertIsNone(undo.quietly(aihub.HERE, self.root))

    def test_low_reads_the_disk(self):
        usage = lambda total, free: patch.object(undo.shutil, 'disk_usage', lambda p: shutil._ntuple_diskusage(total, total - free, free)); patch.stopall(); low = undo.low
        for total, free, want in ((100, 4, True), (100, 6, False), (300, 14, True), (300, 16, False), (1000, 19, True), (1000, 40, False), (4000, 19, True), (4000, 21, False)):
            with usage(total << 30, free << 30): self.assertEqual(low(self.top), want, (total, free))

    def test_no_space_in_the_middle_leaves_the_older_moments(self):
        for i in range(20): self.put(f'f{i}', f'one {i}')
        self.keep()
        for i in range(20): self.put(f'f{i}', f'two {i}')
        real, n = undo.put, [0]
        def full(place, h, data):
            n[0] += 1
            if n[0] > 7: raise OSError(errno.ENOSPC, 'No space left on device')
            return real(place, h, data)
        with patch.object(undo, 'put', full): self.assertIsNone(undo.quietly(aihub.HERE, self.root, budget=None))
        self.assertIn('No space left', self.logged[-1]); self.assertEqual(len(self.moments()), 1)
        with patch.object(undo, 'put', side_effect=OSError(errno.ENOSPC, 'x')), self.assertRaisesRegex(RuntimeError, 'could not be kept first .* nothing was changed'): self.back(1)
        self.assertEqual((self.root / 'f3').read_text(), 'two 3'); self.back(1); self.assertEqual((self.root / 'f3').read_text(), 'one 3')

    def test_a_disk_that_fills_up_while_files_come_back(self):
        for i in range(9): self.put(f'f{i}', f'one {i}')
        self.keep()
        for i in range(9): self.put(f'f{i}', f'two {i}')
        real, n = os.replace, [0]
        def full(a, b):
            if str(b).startswith(str(self.root) + os.sep) and '.aihub' not in Path(b).relative_to(self.root).parts:
                n[0] += 1
                if n[0] > 4: raise OSError(errno.ENOSPC, 'No space')
            return real(a, b)
        with patch.object(undo_back.os, 'replace', full): got = self.back(1)
        self.assertEqual((got['change'], len(got['left'])), (4, 5)); self.assertEqual({v[1][:3] for v in self.tree().values()}, {b'one', b'two'}); self.assertFalse([x for x in self.tree() if undo.TEMP in x])
        with patch.object(undo_back.undo, 'room', lambda p, n: False), self.assertRaisesRegex(RuntimeError, 'no room'): self.back(1)

    @unittest.skipIf(os.name == 'nt', 'kill -9')
    def test_killed_half_way(self):
        for i in range(400): self.put(f'd{i % 9}/f{i}', f'one {i}')
        self.keep(); before = self.tree(); code = ("import sys,time;sys.path.insert(0,sys.argv[1]);from pathlib import Path;import aihub;from aihubclient import undo;aihub.CONFIG=Path(sys.argv[2]);aihub.AGENT_CONFIG=aihub.CONFIG.with_name('agent.json');"
            "undo.low=lambda p:False;real=undo.put\ndef slow(*a):\n real(*a);print('.',flush=True);time.sleep(0.01)\nundo.put=slow\nundo.keep(aihub.HERE,sys.argv[3],budget=None)")
        for i in range(400): self.put(f'd{i % 9}/f{i}', f'two {i}')
        for after in (1, 40):
            p = subprocess.Popen([sys.executable, '-c', code, str(CLIENT), str(aihub.CONFIG), str(self.root)], stdout=subprocess.PIPE)
            for _ in range(after): p.stdout.readline()
            p.send_signal(signal.SIGKILL); p.wait(); p.stdout.close(); self.assertEqual(len(self.moments()), 1)
        self.assertEqual(self.keep()['n'], 2); self.back(1); self.assertEqual(self.tree(), before)
        for p in (undo.box(aihub.HERE) / 'objects').rglob('*'):
            if p.is_file(): os.utime(p, (1, 1))
        (undo.box(aihub.HERE) / 'objects/part-1-x').write_bytes(b'half'); os.utime(undo.box(aihub.HERE) / 'objects/part-1-x', (1, 1)); undo.sweep(aihub.HERE, self.db()); self.whole()

    def test_two_at_once(self):
        self.put('a')
        with undo.locked(aihub.HERE, self.root) as mine:
            self.assertTrue(mine)
            with undo.locked(aihub.HERE, self.root) as other: self.assertFalse(other)
            self.assertIsNone(self.keep())
            other = self.top / 'other'; other.mkdir(); (other / 'x').write_text('x'); self.assertEqual(undo.keep(aihub.HERE, other, budget=None)['n'], 1)   # another folder does not wait
        self.assertEqual(self.keep()['n'], 1)

    def test_a_clock_that_was_set(self):
        self.put('a', '1'); now = time.time()
        with patch.object(undo.time, 'time', lambda: now + 400 * 86400): self.keep()
        lock = undo._lock_path(aihub.HERE, self.root); self.assertTrue(undo.soon(aihub.HERE, self.root)); os.utime(lock, (now + 9e5,) * 2); self.assertFalse(undo.soon(aihub.HERE, self.root)); self.put('a', '22'); self.assertEqual(self.keep()['n'], 2); self.assertEqual(len(self.moments()), 2); self.assertLess(max(r[0] for r in self.db().execute('SELECT seen FROM moments')), now + 60)
        with patch.object(undo.time, 'time', lambda: now + 8 * 86400): self.put('a', '333'); self.keep()   # their days count from the clock's return
        self.assertEqual([m[0] for m in self.moments()], [3]); self.whole()

    def test_a_damaged_list(self):
        self.put('a', '1'); self.keep(); (undo.box(aihub.HERE) / 'undo.sqlite3').write_bytes(b'garbage' * 500); self.assertEqual(self.keep()['n'], 1); self.assertTrue((undo.box(aihub.HERE) / 'undo.sqlite3.damaged').exists()); self.assertIn('damaged', self.logged[0])


class BudgetTests(Base):
    def slow(self, cost, clock=None):
        """Every file read takes `cost` seconds, on a clock of the test's own."""
        clock = clock or [100.0]; real = undo.read
        def read(path): clock[0] += cost; return real(path)
        for p in (patch.object(undo, 'read', read), patch.object(undo.time, 'monotonic', lambda: clock[0])): p.start(); self.addCleanup(p.stop)
        return clock

    def test_what_a_hook_has_no_time_for_is_done_beside_the_agent(self):
        for i in range(50): self.put(f'f{i:02d}', f'one {i}')
        self.slow(0.1); self.assertEqual(self.keep(budget=2)['state'], 'going'); [argv] = self.spawned; self.assertEqual(argv[-6:], ['undo', 'finish', '--folder', str(self.root), '--moment', '1'])
        had = set(undo.rows_at(self.db(), 1, 1)); self.assertTrue(0 < len(had) < 50); late = sorted({f'f{i:02d}' for i in range(50)} - had); time.sleep(0.05)
        self.put(late[0], 'the agent was faster'); os.unlink(self.root / late[1]); self.put(sorted(had)[0], 'changed after it was kept')
        with patch.object(undo_back.os, 'nice', lambda n: None, create=True): undo_back.main(aihub.HERE, argv[-5:])
        [m] = self.moments(); self.assertEqual(m[:2], (1, 'part')); self.assertGreaterEqual(m[2], 1)
        rows = undo.rows_at(self.db(), 1, 1); self.assertEqual((rows[late[0]].kind, rows[late[0]].note), ('x', 'late')); self.assertNotIn(late[1], rows); self.assertEqual(len(rows), 49); self.assertEqual(list(self.back(1)['left']), [late[0]]); self.assertEqual((self.root / sorted(had)[0]).read_text()[:3], 'one'); self.assertEqual((self.root / late[0]).read_text(), 'the agent was faster')

    def test_finished_with_nothing_missed_it_is_whole(self):
        for i in range(50): self.put(f'f{i}', f'one {i}')
        self.slow(0.1); self.keep(budget=2); undo.finish(aihub.HERE, str(self.root), 1); self.assertEqual(self.moments()[0][:3], (1, 'whole', 0)); self.assertEqual(len(undo.rows_at(self.db(), 1, 1)), 50); self.whole()

    def test_a_folder_that_is_known_to_take_long_does_not_hold_the_agent(self):
        self.put('a', '1'); self.keep(); self.db().execute('UPDATE folders SET took=9')
        with patch.object(undo, 'walk', side_effect=AssertionError): self.assertEqual(self.keep(budget=2), dict(n=2, state='going', same=False))
        undo.finish(aihub.HERE, str(self.root), 2); self.assertEqual([m[:2] for m in self.moments()], [(1, 'whole')])   # nothing had changed: no moment of its own
        self.db().execute('UPDATE folders SET took=9'); self.put('a', '22'); time.sleep(0.05); self.keep(budget=2); undo.finish(aihub.HERE, str(self.root), 2); self.assertEqual([m[:2] for m in self.moments()], [(1, 'whole'), (2, 'whole')]); self.assertEqual(undo.rows_at(self.db(), 1, 2)['a'].size, 2)

    def test_two_hundred_thousand_files(self):
        """The look itself, on a made-up listing: it stops at its time, and unchanged files cost no reading."""
        st = os.stat(self.put('a')); clock = [0.0]
        def listing(root, skip, late=None):
            for i in range(200000):
                if not i % 64: clock[0] += 0.005; late()
                yield f'd{i // 1000}/f{i}', 'file', st
        old = undo.Row((1, 'f', 'h', 1, 0o644, undo.sig(st), b'', '')); rows = {f'd{i // 1000}/f{i}': old for i in range(200000)}
        with patch.object(undo, 'walk', listing), patch.object(undo.time, 'monotonic', lambda: clock[0]), patch.object(undo, 'read', side_effect=AssertionError):
            look = undo.Look(aihub.HERE, self.root, rows, undo.settings(aihub.HERE), deadline=2.0).run(); self.assertFalse(look.done); self.assertLess(clock[0], 2.1); self.assertEqual(look.changes, {})
            look = undo.Look(aihub.HERE, self.root, rows, undo.settings(aihub.HERE)).run(); self.assertTrue(look.done); self.assertEqual((look.changes, look.files), ({}, 200000))


class RoomTests(Base):
    def at(self, days, **files):
        for n, d in files.items(): self.put(n, d)
        now = time.time()
        with patch.object(undo.time, 'time', lambda: now - days * 86400): return self.keep()['n']

    def test_seven_days(self):
        self.at(9, a='1', b='same'); self.at(8, a='22'); self.at(3, a='333'); self.assertEqual([m[0] for m in self.moments()], [1, 2, 3]); self.at(0, a='4444'); self.assertEqual([m[0] for m in self.moments()], [3, 4]); self.whole()
        self.back(3); self.assertEqual((self.root / 'b').read_text(), 'same'); self.assertEqual((self.root / 'a').read_text(), '333')

    def test_a_cap_and_the_newest_of_each_project_last(self):
        kb = lambda c: bytes([c]) * 100000; aihub.save(aihub.AGENT_CONFIG, dict(projects={}, undo=dict(gb=0.00035)))   # about 375 KB
        other = self.top / 'other'; other.mkdir(); (other / 'x').write_bytes(kb(1)); undo.keep(aihub.HERE, other, budget=None)
        for i in range(2, 7): self.put('a', kb(i)); self.keep()
        rows = self.db().execute('SELECT folder,n FROM moments ORDER BY folder,n').fetchall(); self.assertEqual(rows, [(1, 1), (2, 4), (2, 5)]); self.whole()
        self.put('a', kb(4)); (other / 'x').write_bytes(kb(9)); self.keep(); self.back(self.moments()[-1][0]); self.whole()

    def test_random_work_never_loses_a_content_another_moment_needs(self):
        rnd = random.Random(7); aihub.save(aihub.AGENT_CONFIG, dict(projects={}, undo=dict(gb=0.000022))); states = {}
        for step in range(60):
            for _ in range(rnd.randint(1, 4)):
                n = rnd.choice('abcdefgh'); p = self.root / n
                if rnd.random() < .3: p.unlink(missing_ok=True)
                else: self.put(n, bytes([rnd.randint(65, 70)]) * rnd.choice((700, 1500, 2500)), rnd.choice((0o644, 0o755)))
            got = self.keep()
            if got: states[got['n']] = self.tree()
            if not step % 10: self.whole()
        kept = [m[0] for m in self.moments()]; self.assertGreater(len(kept), 1); self.assertLess(len(kept), 60); self.whole()
        for n in kept[:-1]:
            to = undo_back.beside(aihub.HERE, self.root, n) if states[n] else None
            if to: self.assertEqual(self.tree(to['to']), states[n])

    def test_a_content_tidied_away_between_the_look_and_the_last_step(self):
        self.put('a', 'same'); self.keep(); self.put('a', 'other'); self.keep(); self.put('b', 'same'); real = undo._write
        def late(*a, **k): undo.object_path(undo.box(aihub.HERE), undo.hashlib.sha256(b'same').hexdigest()).unlink(); return real(*a, **k)
        with patch.object(undo, '_write', late): self.assertEqual(self.keep()['state'], 'whole')
        self.whole()

    def test_more_than_the_cap_in_one_go(self):
        aihub.save(aihub.AGENT_CONFIG, dict(projects={}, undo=dict(gb=0.00001)))
        for i in range(9): self.put(f'f{i}', bytes([i]) * 3000)
        self.keep(); [m] = self.moments(); self.assertGreater(m[3], 0); size = undo.total(self.db()); self.assertLessEqual(size, 0.00001 * (1 << 30))
        for _ in range(3):   # nor is it written, or read, anew each time
            with patch.object(undo, 'read', side_effect=AssertionError): self.assertTrue(self.keep()['same'])
        self.assertEqual(undo.total(self.db()), size); aihub.save(aihub.AGENT_CONFIG, dict(projects={})); self.keep(); self.assertEqual(self.moments()[-1][3], 0); self.assertEqual(self.main().count('new since'), 0)

    def test_clear(self):
        self.put('a', '1'); self.keep(); self.put('a', '22'); self.keep(); self.assertIn('Deleted 2 moments', self.main('clear', '--yes')); self.whole(); self.assertNotIn(b'shop-1/', (undo.box(aihub.HERE) / 'undo.sqlite3').read_bytes()); self.assertEqual(self.keep()['n'], 3)


class BackTests(Base):
    @POSIX
    def test_a_folder_where_a_file_was_and_the_other_way(self):
        self.put('a', 'file'); self.put('b/x', 'x'); self.put('b/y/z', 'z'); os.symlink('a', self.root / 'l'); before = self.tree(); self.keep()
        os.unlink(self.root / 'a'); self.put('a/in/side', 's'); shutil.rmtree(self.root / 'b'); self.put('b', 'now a file'); os.unlink(self.root / 'l'); self.put('l/deep', 'd'); after = self.tree()
        self.assertEqual(undo_back.look_first(aihub.HERE, self.root, 1)[1].counts(), dict(change=0, back=4, way=3, new=0, extra=0, cannot=0, older=0)); got = self.back(1); self.assertEqual(got['left'], {}); self.assertEqual(self.tree(), before); self.back(got['before']); self.assertEqual(self.tree(), after)

    @POSIX
    def test_never_through_a_link_and_never_over_what_was_not_kept(self):
        self.put('d/x', 'mine'); self.put('e', 'e'); self.keep(); shutil.rmtree(self.root / 'd'); out = self.top / 'out'; out.mkdir(); (out / 'x').write_text('theirs'); os.symlink(out, self.root / 'd')
        os.unlink(self.root / 'e'); self.put('e/.git/config', 'a repository of its own')
        got = self.back(1); self.assertEqual((out / 'x').read_text(), 'theirs'); self.assertFalse(os.path.islink(self.root / 'd')); self.assertEqual((self.root / 'd/x').read_text(), 'mine')
        self.assertEqual(list(got['left']), ['e']); self.assertEqual((self.root / 'e/.git/config').read_text(), 'a repository of its own')
        rows = {'../evil': undo.Row((1, 'f', undo.hashlib.sha256(b'mine').hexdigest(), 4, 0o644, '', b'', ''))}   # a list somebody changed by hand
        with self.assertRaises(undo_back.Skip): undo_back._write_one(aihub.HERE, str(self.root), '../evil', rows['../evil'], None)
        self.assertFalse((self.root.parent / 'evil').exists())

    def test_a_large_file_that_stands_there_now(self):
        self.put('data', 'small'); self.keep(); os.truncate(self.root / 'data', undo.LARGE + 5); got = self.back(1); self.assertIn('larger than 20 MB', got['left']['data']); self.assertEqual((self.root / 'data').stat().st_size, undo.LARGE + 5)
        to = undo_back.beside(aihub.HERE, self.root, 1)['to']; self.assertEqual((Path(to) / 'data').read_text(), 'small'); self.assertTrue(to.startswith(str(self.root) + '-undo-2'))

    def test_somebody_writes_while_files_come_back(self):
        self.put('a', 'one'); self.put('b', 'one'); self.keep(); self.put('a', 'two'); self.put('b', 'two'); real = undo_back._write_one
        def first(hub, root, name, *more):
            if name == 'b': self.put('b', 'an agent, just now')
            return real(hub, root, name, *more)
        with patch.object(undo_back, '_write_one', first): got = self.back(1)
        self.assertEqual(list(got['left']), ['b']); self.assertEqual((self.root / 'b').read_text(), 'an agent, just now'); self.assertEqual((self.root / 'a').read_text(), 'one')

    def test_a_yes_counts_for_what_was_shown(self):
        self.put('a', 'one'); self.keep(); self.put('a', 'two'); mark = undo_back.look_first(aihub.HERE, self.root, 1)[1].mark(); self.put('a', 'three')
        with self.assertRaisesRegex(RuntimeError, 'changed since you looked'): self.back(1, expect=mark)
        self.assertEqual((self.root / 'a').read_text(), 'three'); self.assertEqual(self.back(1, expect=undo_back.look_first(aihub.HERE, self.root, 1)[1].mark())['change'], 1)

    def test_a_copy_that_was_damaged(self):
        self.put('a', 'one'); self.put('b', 'bbb'); self.keep(); h = undo.rows_at(self.db(), 1, 1); undo.object_path(undo.box(aihub.HERE), h['a'].hash).write_text('eno'); undo.object_path(undo.box(aihub.HERE), h['b'].hash).unlink()
        os.unlink(self.root / 'a'); os.unlink(self.root / 'b'); got = self.back(1); self.assertEqual(got['left'], {'a': 'its copy is damaged', 'b': 'its copy is gone'}); self.assertEqual(self.tree(), {})

    def test_the_whole_folder_was_deleted(self):
        self.put('a/b', 'one'); self.keep(); shutil.rmtree(self.root); text = self.main('1', '--folder', str(self.root), '--yes', cwd=self.top); self.assertEqual((self.root / 'a/b').read_text(), 'one'); self.assertIn('aihub.py init PROJECT_ID', text)
        with self.assertRaisesRegex(RuntimeError, 'There are some of: ' + str(self.root)): self.main(cwd=self.top)

    def test_a_running_sync_is_not_disturbed(self):
        self.put('a', '1'); self.keep(); self.put('a', '2')
        with aihub.Lock(self.root), self.assertRaises(aihub.SyncBusy): self.back(1)
        self.assertEqual((self.root / 'a').read_text(), '2')

    def test_a_disk_that_ignores_case(self):
        self.put('Readme.md', 'one'); self.put('Docs/Guide.md', 'g')
        with ignoring_case(self.top):
            self.keep(); os.rename(self.root / 'Readme.md', self.root / 'x'); os.rename(self.root / 'x', self.root / 'README.md'); (self.root / 'README.md').write_text('two'); self.assertEqual(self.keep()['n'], 2)
            got = self.back(1); self.assertEqual(got['left'], {})
        self.assertEqual(sorted(x for x in self.tree()), ['Docs/Guide.md', 'Readme.md']); self.assertEqual((self.root / 'Readme.md').read_text(), 'one')

    def test_windows_paths_and_a_read_only_file(self):
        """As far as a mock goes: a file that is there and read-only is let go of before it is replaced, as Windows wants it."""
        self.put('a', 'one'); self.keep(); self.put('a', 'two'); real, n = os.replace, []
        def refuse(a, b):
            if str(b) == str(self.root / 'a') and not n: n.append(1); raise PermissionError(errno.EACCES, 'Access is denied')
            return real(a, b)
        row = undo.rows_at(self.db(), 1, 1)['a']; plan = undo_back.look_first(aihub.HERE, self.root, 1)[1]
        class Nt:
            name = 'nt'
            def __getattr__(self, k): return getattr(os, k)
        with patch.object(undo_back, 'os', Nt()), patch.object(Nt, 'replace', staticmethod(refuse), create=True), patch.object(Nt, 'lstat', staticmethod(lambda p: type('S', (), {k: getattr(os.lstat(p), k) for k in ('st_mode', 'st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_ino')} | {'st_reparse_tag': 0})()), create=True):
            undo_back._write_one(aihub.HERE, str(self.root), 'a', row, plan)
        self.assertEqual((self.root / 'a').read_text(), 'one')


class CommandTests(Base):
    def test_the_list_show_and_a_single_file(self):
        self.put('src/a.py', 'one'); self.put('src/b.py', 'one'); self.put('c', 'c'); self.keep(); self.put('src/a.py', 'two'); os.unlink(self.root / 'src/b.py'); self.put('n', 'n'); self.keep('tool'); self.put('c', 'cc')
        text = self.main(cwd=self.root / 'src'); self.assertIn('before Claude Code worked: 2 files changed since, 1 deleted since, 1 new since', text); self.assertIn('while Claude Code worked: 1 file changed since', text); self.assertIn('keeps 7 days and at most 2 GB', text)
        text = self.main('show', '1'); self.assertEqual([x for x in text.splitlines()[2:]], ['changed  c', 'changed  src/a.py', 'deleted  src/b.py', 'new      n'])
        with patch.object(sys, 'stdin', io.StringIO('')), self.assertRaisesRegex(RuntimeError, 'Say yes with --yes'): self.main('1')
        self.assertIn('1 file brought back that was deleted', self.main('1', 'b.py', '--yes', cwd=self.root / 'src')); self.assertEqual((self.root / 'src/a.py').read_text(), 'two'); self.main('1', 'src', '--yes'); self.assertEqual((self.root / 'src/a.py').read_text(), 'one'); self.assertEqual((self.root / 'c').read_text(), 'cc')
        with self.assertRaisesRegex(RuntimeError, 'no such file: nope'): self.main('1', 'nope', '--yes')
        with self.assertRaisesRegex(RuntimeError, 'not in this folder'): self.main('1', '../../x', '--yes')
        with self.assertRaisesRegex(RuntimeError, 'no moment 99 here: they go from 1 to'): self.main('show', '99')
        self.assertIn('Nothing to bring back', self.main('1', 'src', '--yes'))

    def test_a_terminal_is_asked(self):
        self.put('a', '1'); self.keep(); self.put('a', '2')
        class Tty(io.StringIO):
            def isatty(self): return True
        for said, want in (('n\n', '2'), ('y\n', '1')):
            with patch.object(sys, 'stdin', Tty(said)): self.main('1')
            self.assertEqual((self.root / 'a').read_text(), want)

    def test_on_off_and_what_was_chosen_stays(self):
        self.assertIn('Undo is off', self.main('off')); self.assertIs(aihub.load(aihub.AGENT_CONFIG)['undo'], False); self.main('on'); self.assertNotIn('undo', aihub.load(aihub.AGENT_CONFIG)); self.main('on', '--days', '3', '--gb', '1.5'); self.assertEqual(aihub.load(aihub.AGENT_CONFIG)['undo'], dict(days=3, gb=1.5))
        self.main('off'); self.assertFalse(undo.settings(aihub.HERE)['on']); self.main('on'); self.assertEqual(undo.settings(aihub.HERE), dict(on=True, days=3, gb=1.5)); self.assertIn('0 moments of 0 folder(s)', self.main('status'))

    def test_the_program_itself(self):
        self.put('a', '1'); run = lambda *a, stdin='': subprocess.run([sys.executable, str(CLIENT / 'aihub.py'), '--config', str(aihub.CONFIG), *a], cwd=self.root, capture_output=True, text=True, input=stdin, env={**os.environ, 'HOME': str(self.top)})
        r = run('undo', 'status'); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('0 moments', r.stdout); r = run('undo', '-h'); self.assertIn('--beside', r.stdout); r = run('undo', '7'); self.assertEqual(r.returncode, 1)


class HookTests(Base):
    def hook(self, client, **payload):
        with patch.object(aihub, 'report_status', lambda *a, **k: None), patch.object(aihub, 'remember_conversation', lambda *a, **k: None), patch.object(aihub, 'report_tokens', lambda *a, **k: None):
            out = io.StringIO()
            with contextlib.redirect_stdout(out): aihub.hook(client, dict(cwd=str(self.root), session_id='s1', **payload))
        self.assertEqual(out.getvalue(), '')   # Claude adds what a prompt hook prints to the conversation

    def test_each_agent_at_the_start_of_a_turn(self):
        self.put('a', '1'); self.hook('claude-prompt', prompt='do it'); self.put('a', '22'); self.hook('claude-prompt', prompt='again', agent='codex'); self.put('a', '333'); self.hook('opencode-status', state='working', prompt='x', directory=str(self.root)); self.put('a', '4444'); self.hook('opencode-status', state='working')
        self.assertEqual(self.db().execute('SELECT agent,why FROM moments ORDER BY n').fetchall(), [('claude', 'prompt'), ('codex', 'prompt'), ('opencode', 'prompt')])

    def test_codex_without_the_kit_at_the_end_of_a_turn(self):
        self.put('a', '1')
        with patch.object(aihub.client_part('save_problems'), 'save_turn', side_effect=RuntimeError('no hub')), self.assertRaises(RuntimeError): self.hook('codex', **{'input-messages': ['do it'], 'last-assistant-message': 'done'})
        self.assertEqual(self.db().execute('SELECT agent,why FROM moments').fetchall(), [('codex', 'turn')])

    def test_during_a_turn_once_in_two_minutes(self):
        self.put('a', '1'); self.hook('claude-prompt', prompt='p'); self.put('a', '22'); self.hook('claude-tool', tool_name='Edit'); self.assertEqual(len(self.moments()), 1); lock = undo._lock_path(aihub.HERE, self.root); os.utime(lock, (time.time() - 121,) * 2)
        self.hook('claude-tool', tool_name='Edit'); self.assertEqual([m[4] for m in self.moments()], ['prompt', 'tool']); self.put('a', '333'); self.hook('claude-tool', tool_name='Bash'); self.assertEqual(len(self.moments()), 2)

    def test_a_fault_never_reaches_the_agent(self):
        self.put('a', '1')
        with patch.object(undo, 'connect', side_effect=sqlite3.OperationalError('database is locked')): self.hook('claude-prompt', prompt='p')
        self.assertIn('was not kept: database is locked', self.logged[-1])

    def test_before_a_sync_writes_over_files(self):
        hub = Hub(); hub.save({'a': b'hub one', 'b': b'b'}); self.put('own.txt', 'never saved')
        with hub.connected(), patch.object(aihub, 'log', lambda *a: self.logged.append(a)):
            aihub.save(self.root / '.aihub/state.json', dict(project='p', revision=0, manifest={})); aihub.pull(self.root); self.assertEqual([m[4] for m in self.moments()], ['pull']); hub.save({'a': b'hub two'}, ['b']); aihub.pull(self.root)
        self.assertEqual([m[4] for m in self.moments()], ['pull', 'pull']); rows = undo.rows_at(self.db(), 1, 2); self.assertEqual(set(rows), {'a', 'b', 'own.txt'}); self.back(2); self.assertEqual(((self.root / 'a').read_text(), (self.root / 'b').read_text()), ('hub one', 'b'))

    def test_the_copies_are_never_part_of_a_push(self):
        home = self.top; aihub.save(home / '.aihub/state.json', dict(project='home', revision=0, manifest={})); self.put('.env', 'K=1'); self.keep(); (home / 'notes.txt').write_text('n')
        for git in (False, True):
            if git and not shutil.which('git'): continue
            if git: subprocess.run(['git', 'init', '-q'], cwd=home, check=True)
            names = set(aihub.scan(home, False, {})); self.assertIn('notes.txt', names); self.assertFalse([n for n in names if 'undo' in n], names)
        got = undo.keep(aihub.HERE, home, budget=None); rows = undo.rows_at(self.db(), 2, got['n']); self.assertIn('notes.txt', rows); self.assertFalse([n for n in rows if n.startswith('cfg')])   # nor does it keep itself, or this client's own files


class HubTests(Base):
    def ask(self, how, **more):
        self.answers['undo_request'] = dict(how=how, **more); self.answers.setdefault('undo_report', {'kept': True}); conf = aihub.agent_config()
        status, text = receiver.handle_task(aihub.HERE, dict(id='t1', kind='undo', name='ur_1', project=''), conf); return status, text.splitlines()[0], json.loads(text.splitlines()[-1]) if text.count('\n') else {}

    def test_the_hub_hears_no_name(self):
        self.put('very-secret-name.txt', 'very secret words'); self.keep(); self.put('very-secret-name.txt', 'x'); self.keep(); self.answers['undo_report'] = {'kept': True}; self.assertTrue(undo_back.report(aihub.HERE)); self.assertIsNone(undo_back.report(aihub.HERE))
        [(_, a)] = [c for c in self.calls if c[0] == 'undo_report']; d = a['data']; text = json.dumps(self.calls); self.assertNotIn('secret', text); self.assertNotIn('shop"', text); self.assertNotIn(str(self.top), text)
        self.assertEqual(sorted(d), ['bytes', 'days', 'folders', 'gb', 'on', 'remote', 'stopped']); [f] = d['folders']; self.assertEqual((f['project'], [m['n'] for m in f['moments']], f['moments'][0]['files'], f['moments'][0]['whole']), ('shop-1', [2, 1], 1, True)); self.assertEqual(d['bytes'], 18)

    def test_an_older_hub_is_left_alone(self):
        self.put('a'); self.keep(); self.assertFalse(undo_back.report(aihub.HERE)); undo_back.report_undo(aihub.HERE); self.assertEqual(self.logged, []); self.assertFalse(aihub.CONFIG.with_name('undo-told.json').exists())

    def test_count_then_a_yes_then_back(self):
        self.put('a', 'one'); self.put('b', 'b'); self.keep(); self.put('a', 'two'); os.unlink(self.root / 'b'); self.put('n'); at = self.db().execute('SELECT at FROM moments').fetchone()[0]; f = dict(folder=undo_back.folder_id(self.root), moment=1, at=round(at, 3))
        status, words, got = self.ask('count', **f); self.assertEqual((status, got['change'], got['back'], got['new']), ('done', 1, 1, 1)); self.assertEqual(words, '1 file goes back to how it was, 1 file deleted since comes back, 1 file made since stays.'); self.assertEqual((self.root / 'a').read_text(), 'two')
        with self.assertRaisesRegex(RuntimeError, 'Nobody said yes'): self.ask('place', **f)
        with self.assertRaisesRegex(RuntimeError, 'changed since you looked'): self.ask('place', expect='0' * 16, **f)
        status, words, done = self.ask('place', expect=got['mark'], **f); self.assertEqual((status, (self.root / 'a').read_text(), done['before']), ('done', 'one', 2)); self.assertNotIn('left', done)
        status, words, got = self.ask('beside', **f); self.assertIn('beside the project', words); self.assertNotIn('shop', words); self.assertEqual(len(list(self.root.parent.glob('shop-undo-*'))), 1)
        with self.assertRaisesRegex(RuntimeError, 'not there any more'): self.ask('count', **dict(f, at=5))
        with self.assertRaisesRegex(RuntimeError, 'no moments of that folder'): self.ask('count', **dict(f, folder='x'))

    def test_this_computer_may_refuse(self):
        self.put('a'); self.keep(); aihub.save(aihub.AGENT_CONFIG, dict(projects={}, undo_remote=False))
        for how in ('on', 'off', 'clear', 'count', 'place', 'beside'): self.assertEqual(self.ask(how)[0], 'skipped')
        self.assertEqual(self.calls, []); self.assertFalse(undo_back.told(aihub.HERE)['remote']); self.assertEqual(len(self.moments()), 1)

    def test_on_off_clear_and_an_error_without_a_name(self):
        self.put('a'); self.keep(); self.assertEqual(self.ask('off')[0], 'done'); self.assertFalse(undo.settings(aihub.HERE)['on']); self.assertEqual(self.ask('clear')[1], '1 moment deleted.'); self.ask('on'); self.assertTrue(undo.settings(aihub.HERE)['on'])
        with self.assertRaisesRegex(RuntimeError, 'update it'): self.ask('dance')
        self.keep(); at = self.db().execute('SELECT at FROM moments').fetchone()[0]
        with patch.object(undo_back, 'beside', side_effect=PermissionError(errno.EACCES, 'no', '/home/x/secret')): got = self.ask('beside', folder=undo_back.folder_id(self.root), moment=2, at=at)
        self.assertEqual(got[0], 'failed'); self.assertNotIn('secret', got[1])
        with aihub.Lock(self.root):
            mark = undo_back.look_first(aihub.HERE, self.root, 2)[1].mark(); got = self.ask('place', folder=undo_back.folder_id(self.root), moment=2, at=at, expect=mark)
        self.assertEqual(got[0], 'failed'); self.assertNotIn(str(self.top), got[1])

    def test_a_request_runs_beside_the_receivers_loop(self):
        t = dict(id='t1', kind='undo', name='ur_1', project=''); self.assertTrue(receiver_jobs.is_long(aihub.HERE, t, dict(projects={}))); receiver_jobs.add(aihub.HERE, t, receiver_jobs.key_of(t, dict(projects={}))); [job] = receiver_jobs.listed(aihub.HERE); self.assertEqual(job['lane'], 'watch')


class SecondLookTests(Base):
    """What a second look found (hub 1.266.0): an older version under a moment's name, moments that went while a keep was at work, limits nobody looked at."""
    def another(self):
        A = self.top / 'work' / 'other'; aihub.save(A / '.aihub' / 'state.json', dict(project='o', revision=0, manifest={})); (A / 'z').write_text('z'); return A

    def age(self, days): self.db().execute('UPDATE moments SET at=at-?,seen=seen-?', (days * 86400,) * 2)

    def objects(self): return [p for p in (undo.box(aihub.HERE) / 'objects').rglob('*') if p.is_file()]

    def begun(self):
        """A moment whose copying goes on beside the agent, all of it."""
        self.db().execute('UPDATE folders SET took=9'); self.assertEqual(self.keep(budget=2.0)['state'], 'going'); time.sleep(0.05)

    def test_an_older_version_is_never_called_how_it_was(self):
        for i in range(4): self.put(f'd{i}/f', 'version one')
        self.keep(); self.put('d0/f', 'version two, by hand, never saved'); time.sleep(0.05); self.begun(); self.put('d0/f', 'version three, by the agent'); os.unlink(self.root / 'd1/f'); undo.finish(aihub.HERE, str(self.root), 2)
        self.assertEqual(self.moments()[-1][:3], (2, 'part', 2)); text = self.main('show', '2'); self.assertIn('not kept d0/f (changed or made before it could be kept)', text); self.assertIn('deleted  d1/f (comes back in an older version)', text)
        text = self.main('2', '--yes'); self.assertIn('1 file brought back that was deleted (1 of them in an older version). 1 file could not be brought back.', text); self.assertIn('This moment is not complete: 2 files changed before they could be kept.', text); self.assertIn('not d0/f: changed or made before', text)
        self.assertEqual((self.root / 'd0/f').read_text(), 'version three, by the agent'); self.assertEqual((self.root / 'd1/f').read_text(), 'version one')   # nothing stood there: better than nothing, and it says so
        self.back(1); self.assertEqual((self.root / 'd0/f').read_text(), 'version one'); self.whole()   # the earlier moment has it, under its own time
        self.put('d1/f', 'made anew'); self.assertIn('d1/f', self.back(2)['left']); self.assertEqual((self.root / 'd1/f').read_text(), 'made anew')
        got = undo_back.beside(aihub.HERE, self.root, 2); self.assertEqual((got['older'], (Path(got['to']) / 'd1/f').read_text()), (1, 'version one')); self.assertIn('d0/f', got['left']); self.assertFalse((Path(got['to']) / 'd0/f').exists())

    def test_what_the_first_half_kept_is_not_missed(self):
        self.put('a', 'one'); self.put('b', 'one'); self.keep(); self.put('a', 'two'); time.sleep(0.05); real = undo.walk
        def cut(*a): yield from (x for x in real(*a) if x[0] == 'a'); raise undo.Late()
        with patch.object(undo, 'walk', cut): self.assertEqual(self.keep(budget=9)['state'], 'going')
        time.sleep(0.05); os.unlink(self.root / 'a'); undo.finish(aihub.HERE, str(self.root), 2); self.assertEqual(self.moments()[-1][:3], (2, 'whole', 0)); self.back(2); self.assertEqual((self.root / 'a').read_text(), 'two'); self.whole()

    def test_exact_needs_a_whole_moment(self):
        for i in range(5): self.put(f'f{i}', str(i))
        self.keep(); undo.clear(aihub.HERE); self.begun(); self.put('f0', 'changed'); before = self.tree(); n = self.moments()[-1][0]   # the computer went off before the rest was kept
        with self.assertRaisesRegex(RuntimeError, 'not complete: it was cut off .* without --exact'): self.main(str(n), '--exact', '--yes')
        with self.assertRaisesRegex(RuntimeError, 'without --exact'): self.back(n, exact=True)
        self.assertEqual(self.tree(), before); self.assertEqual(len(self.moments()), 1); self.assertIn('it was cut off', self.main(str(n), '--yes'))

    @POSIX
    def test_exact_leaves_a_folder_nobody_could_look_into(self):
        self.put('a', '1'); self.put('shut/x', 'was there'); real = os.scandir
        def deny(p):
            if str(p).endswith('shut'): raise PermissionError(errno.EACCES, 'no')
            return real(p)
        with patch.object(undo.os, 'scandir', deny): self.assertEqual(self.keep()['state'], 'whole')
        self.put('new', 'n'); self.main('1', '--exact', '--yes'); self.assertEqual(set(self.tree()), {'a', 'shut/x'})

    def went_meanwhile(self, meanwhile):
        for i in range(5): self.put(f'f{i}', str(i))
        self.keep(); self.age(8); self.put('f0', 'new'); real = undo._write; went = []
        def late(*a, **k):
            if not went: went.append(1); meanwhile()
            return real(*a, **k)
        with patch.object(undo, '_write', late): self.assertEqual(self.keep(), dict(n=2, state='whole', same=False))
        self.assertEqual(len(undo.rows_at(self.db(), undo.folder_row(self.db(), self.root)[0], 2)), 5); self.whole(); shutil.rmtree(self.root)
        got = self.back(2); self.assertEqual((got['back'], got['left']), (5, {})); self.assertEqual((self.root / 'f4').read_text(), '4')

    def test_a_moment_has_all_its_files_when_another_folder_made_room_meanwhile(self):
        A = self.another(); self.went_meanwhile(lambda: undo.keep(aihub.HERE, A, 'claude', 'prompt', None))

    def test_a_moment_has_all_its_files_when_all_moments_were_deleted_meanwhile(self): self.went_meanwhile(lambda: undo.clear(aihub.HERE))

    def test_nothing_changed_and_the_moment_it_was_the_same_as_went(self):
        A = self.another(); self.put('a', '1'); self.keep(); self.age(8); real = undo._still; went = []
        def late(*a, **k):
            if not went: went.append(1); undo.keep(aihub.HERE, A, 'claude', 'prompt', None)
            return real(*a, **k)
        with patch.object(undo, '_still', late): self.assertEqual(self.keep(), dict(n=2, state='whole', same=False))
        self.assertEqual(set(undo.rows_at(self.db(), undo.folder_row(self.db(), self.root)[0], 2)), {'a'}); self.whole()

    def test_the_rest_of_a_moment_somebody_deleted_is_not_written(self):
        self.put('a', '1'); self.keep(); self.put('a', '22'); time.sleep(0.05); self.begun(); real = undo._write
        def late(*a, **k): undo.clear(aihub.HERE); return real(*a, **k)
        with patch.object(undo, '_write', late): self.assertIsNone(undo.finish(aihub.HERE, str(self.root), 2))
        self.assertEqual(self.moments(), []); self.assertEqual(self.keep()['state'], 'whole'); self.whole()

    def test_the_days_hold_where_nothing_is_kept_any_more(self):
        for stop in (lambda: aihub.save(aihub.AGENT_CONFIG, dict(projects={}, undo=False)), lambda: setattr(self, 'low', True)):
            self.put('.env', 'SECRET=1'); self.keep(); self.age(6); stop(); undo_back.report_undo(aihub.HERE); self.assertEqual(len(self.moments()), 1)   # its days are not over
            self.age(2); undo_back.report_undo(aihub.HERE); self.assertEqual(len(self.moments()), 1)   # looked an hour ago at most
            os.utime(undo.box(aihub.HERE) / 'locks/tidied', (1, 1)); undo_back.report_undo(aihub.HERE); self.assertEqual((self.moments(), self.objects()), ([], [])); self.assertEqual(self.logged, [])
            aihub.save(aihub.AGENT_CONFIG, dict(projects={})); self.low = False; os.utime(undo.box(aihub.HERE) / 'locks/tidied', (1, 1))

    def test_the_limits_wait_for_somebody_at_work_and_for_settings_that_can_be_read(self):
        self.put('a', '1'); self.keep(); self.age(30)
        with undo.locked(aihub.HERE, self.root): undo.tidy(aihub.HERE)
        self.assertEqual(len(self.moments()), 1); os.utime(undo.box(aihub.HERE) / 'locks/tidied', (1, 1)); aihub.AGENT_CONFIG.write_text('{broken'); undo.tidy(aihub.HERE); self.assertEqual(len(self.moments()), 1); self.assertIn('old moments were not deleted', self.logged[-1])

    def test_copies_no_list_names_go(self):
        self.put('.env', 'SECRET=1'); self.keep(); (undo.box(aihub.HERE) / 'undo.sqlite3').write_bytes(b'garbage' * 2000); self.put('.env', 'SECRET=2'); undo.quietly(aihub.HERE, self.root); self.keep(); self.assertEqual(len(self.objects()), 2)
        for o in self.objects(): os.utime(o, (time.time() - 9 * 86400,) * 2)
        undo_back.report_undo(aihub.HERE); self.assertEqual([o.read_bytes() for o in self.objects()], [b'SECRET=2'])
        (undo.box(aihub.HERE) / 'undo.sqlite3').unlink(); self.age(0)
        for mark in ('tidied', 'swept'): os.utime(undo.box(aihub.HERE) / 'locks' / mark, (1, 1))
        undo_back.report_undo(aihub.HERE); self.assertEqual(self.objects(), []); self.keep()   # nor does it need the list to be there
        (undo.box(aihub.HERE) / 'undo.sqlite3').write_bytes(b'garbage' * 2000); undo.quietly(aihub.HERE, self.root); (undo.box(aihub.HERE) / 'objects/part-1-x').write_bytes(b'being written'); self.main('clear', '--yes'); self.assertEqual([o.name for o in self.objects()], ['part-1-x'])

    def test_a_client_put_back_leaves_the_copies_out(self):
        self.put('.env', 'K=1'); self.keep(); self.assertEqual((undo.box(aihub.HERE) / '.gitignore').read_text(), '*\n')
        (undo.box(aihub.HERE) / '.gitignore').unlink(); self.keep(); self.assertTrue((undo.box(aihub.HERE) / '.gitignore').exists()); home = self.top; aihub.save(home / '.aihub/state.json', dict(project='home', revision=0, manifest={})); (home / 'notes.txt').write_text('n')
        with patch.object(aihub.client_part('sync_rules'), 'own_store', lambda hub, root: ''): names = set(aihub.scan(home, False, {}))   # as 1.97.0, which has never heard of it
        self.assertIn('notes.txt', names); self.assertFalse([n for n in names if 'undo' in n], names)

    def test_what_the_next_save_does_is_said(self):
        self.put('a', '1'); self.keep(); self.put('a', '2')
        with patch.object(sys, 'stdin', io.StringIO('')), self.assertRaisesRegex(RuntimeError, 'The next save from this folder sends them to the hub'): self.main('1')

    def test_before_files_are_written_over_a_keep_at_work_is_waited_for(self):
        import threading
        self.put('a', 'one'); held, go = threading.Event(), threading.Event()
        def other():
            with undo.locked(aihub.HERE, self.root): held.set(); go.wait(20)
        t = threading.Thread(target=other); t.start(); self.addCleanup(t.join); self.addCleanup(go.set); held.wait(20); threading.Timer(0.3, go.set).start()
        self.assertEqual(undo.keep(aihub.HERE, self.root, '', 'pull', 30.0, ['a'])['state'], 'whole')
        with undo.locked(aihub.HERE, self.root): self.assertIsNone(undo.keep(aihub.HERE, self.root, '', 'pull', 0.4, ['a'])); began = time.monotonic(); self.assertIsNone(undo.keep(aihub.HERE, self.root, '', 'pull', 30.0)); self.assertLess(time.monotonic() - began, 5)   # nothing is written over: no waiting


if __name__ == '__main__':
    unittest.main()
