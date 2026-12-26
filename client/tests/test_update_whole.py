"""An update is there whole or not at all, and a version on trial is judged by what it did (client aihub-1.98.0: aihub.py install_whole and the guard at its top,
aihubclient/update_watch.py). The first class ends the program at every single step it takes on the disk, or takes the room on the disk away from there on."""
import contextlib
import errno
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_update_watch as tw  # noqa: E402
from test_update_watch import CLIENT, NEW, OLD, Hub, aihub, program, watch  # noqa: E402

EVERY = 1 if os.environ.get('AIHUB_EVERY_STEP') else 4   # the hub's own test run gives the client's tests a few minutes: there each fourth step, by hand all (45 s)
STEPS = ('os.rename', 'os.remove', 'os.rmdir', 'os.mkdir')


_CODE = {}


def load(here):
    """The program that lies in this folder, as its own module. Translated once for each text, here and not in the processes that end after one step."""
    text = (here / 'aihub.py').read_text(encoding='utf-8'); m = importlib.util.module_from_spec(importlib.util.spec_from_file_location('aihub_here', here / 'aihub.py'))
    if text not in _CODE:
        _CODE[text] = compile(text, str(here / 'aihub.py'), 'exec')
    exec(_CODE[text], m.__dict__); return m


def tree(here):
    return {f.relative_to(here).as_posix(): f.read_text(encoding='utf-8') for f in [*here.glob('*.py'), *here.glob('*.js'), *(here / 'aihubclient').rglob('*.py')]}


@unittest.skipUnless(hasattr(os, 'fork'), 'each step is tried in a process of its own')
class CutOffTests(unittest.TestCase):
    """What an update writes is few files here; what it does with them is what it does with all."""

    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.home = Path(d.name).resolve(); self.here = self.home / 'ai-hub'
        self.old = {'aihub.py': program(OLD)['aihub.py'], 'aihubclient/__init__.py': '', 'aihubclient/a.py': 'v = 1\n', 'aihubclient/b.py': 'v = 1\n', 'aihubclient/same.py': 'v = 0\n'}
        self.old['aihubclient/keep_changes.py'] = (CLIENT / 'aihubclient' / 'keep_changes.py').read_text(encoding='utf-8')
        self.new = {**self.old, 'aihub.py': program(NEW)['aihub.py'], 'aihubclient/a.py': 'v = 2\n', 'aihubclient/b.py': 'v = 2\n', 'aihubclient/added.py': 'v = 2\n'}
        self.config = self.home / 'config.json'; self.config.write_text('{}'); self.before = self.home / 'before'
        for name, text in self.old.items():
            for f in (self.before / name, self.before / '.client-base' / name):
                f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, encoding='utf-8')
        self.reset(self.new_only()); load(self.here); self.reset(self.before); load(self.here)

    def new_only(self):
        d = self.home / 'new'; d.mkdir(); (d / 'aihub.py').write_text(self.new['aihub.py'], encoding='utf-8'); return d

    def reset(self, source):
        shutil.rmtree(self.here, ignore_errors=True); shutil.copytree(source, self.here)

    def child(self, work, at=0, full=False):
        """Run work in a process that is killed at this step on the disk, or that finds no room from there on. Returns (how it ended, steps it took)."""
        r, w = os.pipe(); pid = os.fork()
        if not pid:
            code = 9
            try:
                os.close(r); null = os.open(os.devnull, os.O_WRONLY); os.dup2(null, 1); os.dup2(null, 2); n = [0]; mine = str(self.here)

                def see(event, args):
                    if event == 'open':
                        if not isinstance(args[0], (str, bytes)) or not isinstance(args[2], int) or not args[2] & (os.O_WRONLY | os.O_RDWR) or not args[2] & os.O_CREAT:
                            return
                    elif event not in STEPS:
                        return
                    if not os.fsdecode(args[0]).startswith(mine) or os.fsdecode(args[0]).endswith('/lock'):
                        return
                    n[0] += 1; os.write(w, b'.')
                    if at and n[0] >= at:
                        if not full:
                            os.kill(os.getpid(), signal.SIGKILL)
                        elif event in ('open', 'os.mkdir'):
                            raise OSError(errno.ENOSPC, 'No space left on device')
                sys.addaudithook(see); code = 0 if work() is not False else 3
            except OSError as e:
                code = 28 if e.errno == errno.ENOSPC else 9
            finally:
                os._exit(code)
        os.close(w)
        with os.fdopen(r, 'rb') as f:
            steps = len(f.read())
        return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), steps

    def install(self, trial=True, staged=None):
        def work():
            m = load(self.here); keep = m.keep_part(); seen = m.local_client_files(self.here); write = {n: t.encode() for n, t in (staged or self.new).items() if tree(self.here).get(n) != t}
            m.install_whole(self.here, write, seen, after=lambda: keep.record(self.here, write), trial=watch.opened(self.config) if trial else None)
        return work

    def back(self):
        m = load(self.here); m._trial_again = lambda argv: None; return m.trial_back('a test')

    def start(self):
        """The guard of the program that is on disk, as at any start."""
        m = load(self.here); m._trial_again = lambda argv: None; m._trial_cut(wait=1)

    def whole(self, *versions):
        """All files of one version, with what the hub delivered for it."""
        got = tree(self.here); self.assertIn(got, versions); base = tree(self.here / '.client-base'); self.assertEqual({n: base.get(n) for n in got}, got); return got

    def state(self):
        f = self.here / '.client-trial' / 'state.json'; return json.loads(f.read_text())['state'] if f.exists() else ''

    def test_an_update_that_is_ended_at_any_step(self):
        for trial in (True, False):
            self.reset(self.before); code, steps = self.child(self.install(trial)); self.assertEqual(code, 0); self.whole(self.new); self.assertEqual(self.state(), 'trying' if trial else ''); self.assertGreater(steps, 15)
            mixed = 0
            for at in range(1 + trial, steps + 1, EVERY):
                with self.subTest(trial=trial, at=at):
                    self.reset(self.before); self.assertEqual(self.child(self.install(trial), at)[0], -9); mixed += tree(self.here) not in (self.old, self.new); self.assertEqual(self.child(self.start)[0], 0)
                    self.whole(self.old, self.new); self.assertNotIn(self.state(), ('installing', 'putting')); self.assertEqual(self.child(self.install(trial))[0], 0); self.whole(self.new)   # and the next try takes it
            self.assertGreater(mixed, 0)   # it was cut between the files

    def test_the_way_back_and_the_repair_that_are_ended_at_any_step(self):
        self.assertEqual(self.child(self.install())[0], 0); done = self.home / 'done'; shutil.copytree(self.here, done); code, steps = self.child(self.back); self.assertEqual((code, self.state()), (0, 'back')); self.whole(self.old)
        for at in range(1, steps + 1, EVERY):
            with self.subTest(back=at):
                self.reset(done); self.child(self.back, at); self.assertEqual(self.child(self.start)[0], 0)
                if self.state() == 'trying':   # cut before its first word was written: the version still is on trial
                    self.whole(self.new)
                else:
                    self.whole(self.old); self.assertEqual(self.state(), 'back')
        self.reset(self.before); total = self.child(self.install())[1]
        for cut in range(total - 14, total, 3):
            self.reset(self.before); self.child(self.install(), cut); half = self.home / 'half'; shutil.rmtree(half, ignore_errors=True); shutil.copytree(self.here, half); steps = self.child(self.start)[1]
            for at in range(1, steps + 1, EVERY):
                with self.subTest(cut=cut, repair=at):
                    self.reset(half); self.child(self.start, at); self.assertEqual(self.child(self.start)[0], 0); self.whole(self.old, self.new)

    def test_a_disk_that_is_full_from_any_step_on(self):
        for trial in (True, False):
            self.reset(self.before); steps = self.child(self.install(trial))[1]
            for at in range(1 + trial, steps + 1, EVERY):
                with self.subTest(trial=trial, at=at):
                    self.reset(self.before); code = self.child(self.install(trial), at, True)[0]; self.assertIn(code, (0, 28)); self.whole(self.new if code == 0 else self.old)   # at once, in the same call
                    self.assertNotEqual(self.state(), 'installing') if code else self.assertIn(self.state(), ('', 'trying'))
        self.reset(self.before); self.child(self.install()); done = self.home / 'done'; shutil.copytree(self.here, done); self.assertEqual(self.child(self.back, 1, True)[0], 0)   # no room at all for the way back: the saved files themselves take the place
        self.whole(self.old); self.assertEqual(self.state(), 'back'); self.assertEqual(self.child(self.start)[0], 0); self.whole(self.old)

    def test_a_real_start_and_a_hook_put_it_right(self):
        self.old = {**program(OLD), 'aihubclient/receiver_state.py': program(OLD)['aihubclient/receiver_state.py']}; self.new = program(NEW, receiver=lambda t: t.replace('import contextlib\n', 'import contextlib\nfrom .added import there\n', 1)); self.new['aihubclient/added.py'] = 'there = 1\n'
        shutil.rmtree(self.before)
        for name, text in self.old.items():
            for f in (self.before / name, self.before / '.client-base' / name):
                f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text, encoding='utf-8')
        self.reset(self.before); total = self.child(self.install())[1]; at = total
        while at:   # the last step at which the files are of two versions
            at -= 1; self.reset(self.before); self.child(self.install(), at)
            if tree(self.here) not in (self.old, self.new):
                break
        r = subprocess.run([sys.executable, str(self.here / 'aihub.py'), '--config', str(self.config), 'update', '--help'], capture_output=True, text=True, timeout=60, cwd=str(self.home), env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1'})
        self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('was cut off half way; back to ' + OLD, r.stderr); self.assertIn('usage', r.stdout); self.whole(self.old); self.assertEqual(self.state(), '')

    def test_an_update_by_another_hand_since_is_left_alone(self):
        steps = self.child(self.install())[1]; self.reset(self.before); self.child(self.install(), steps); self.assertEqual(self.state(), 'installing')
        third = {n: t.replace(NEW, 'aihub-9.9.9').replace('v = 2', 'v = 3') for n, t in self.new.items()}
        for n, t in third.items():
            (self.here / n).write_text(t, encoding='utf-8')
        self.assertEqual(self.child(self.start)[0], 0); self.assertEqual((tree(self.here), self.state()), (third, ''))

    def test_a_start_beside_an_update_that_goes_on_waits_and_touches_nothing(self):
        steps = self.child(self.install())[1]; self.reset(self.before); self.child(self.install(), steps - 5); self.assertEqual(self.state(), 'installing'); half = tree(self.here); m = load(self.here)
        with m._trial_lock(0) as free:
            self.assertTrue(free); t = time.monotonic(); self.assertEqual(self.child(self.start)[0], 0); self.assertGreater(time.monotonic() - t, .9); self.assertEqual((tree(self.here), self.state()), (half, 'installing'))
            with self.assertRaises(RuntimeError), mock.patch.object(m, '_trial_lock', lambda wait: contextlib.nullcontext(False)):
                m.install_whole(self.here, {}, {})
        with self.assertRaises(m.ClientMoved):   # what was made ready for other files is not put on these
            m.install_whole(self.here, {}, {'aihub.py': 'x'})

    def test_saved_files_that_are_damaged_are_not_put_back(self):
        self.child(self.install()); (self.here / '.client-versions' / OLD / 'aihubclient' / 'a.py').write_text(''); self.assertEqual(self.child(self.back)[0], 3); self.assertEqual((tree(self.here), self.state()), (self.new, 'trying'))

    def test_what_stood_there_stands_again_after_one_that_failed(self):
        self.child(self.install()); done = self.home / 'done'; shutil.copytree(self.here, done); self.assertEqual(self.state(), 'trying'); third = {n: t.replace(NEW, 'aihub-9.9.9').replace('v = 2', 'v = 3') for n, t in self.new.items()}
        steps = self.child(self.install(False, third))[1]; self.assertEqual((tree(self.here), self.state()), (third, '')); self.assertFalse(list((self.here / '.client-trial').glob('base*')))
        for at in range(1, steps + 1, 2 * EVERY - 1):
            with self.subTest(at=at):
                self.reset(done); code = self.child(self.install(False, third), at, True)[0]; got = tree(self.here)
                if code:   # the version before it goes on being on trial, and can still go back
                    self.assertEqual((got, self.state()), (self.new, 'trying')); self.assertEqual(self.child(self.back)[0], 0); self.whole(self.old)
                else:
                    self.assertEqual((got, self.state()), (third, ''))
                self.reset(done); self.child(self.install(False, third), at); self.child(self.start); self.assertIn((tree(self.here), self.state()), [(self.new, 'trying'), (third, '')])
        self.reset(done); self.child(self.back); self.assertEqual(self.child(self.install(True, third), steps // 2, True)[0], 28); m = load(self.here); self.assertEqual((m._trial()['state'], m._trial()['version']), ('back', NEW))   # nor is it forgotten what did not work here

    def test_no_trial_for_a_client_that_knows_of_none(self):
        self.reset(self.before); plain = {**self.new, 'aihub.py': "CLIENT='aihub-1.97.0'\n"}; self.assertEqual(self.child(self.install(staged=plain))[0], 0); self.assertEqual((tree(self.here), self.state()), (plain, ''))


class JudgeTests(tw.WatchTests):
    """What counts against a version on trial, and what does not."""

    def starts(self):
        return aihub._trial().get('starts')

    def argv(self):
        return ['--config', str(self.config), 'agent']

    def test_a_trial_of_a_version_that_is_not_here_any_more_ends(self):
        self.trial(); self.put('aihub.py', "CLIENT='aihub-9.9.9'\n"); self.start(*self.argv()); self.assertEqual((aihub._trial(), self.execs), ({}, []))   # an older client was here in between and a hand put this one
        self.trial(); self.put('aihub.py', f"CLIENT='{OLD}'\n"); self.put('aihubclient/x.py', 'old = 1\n'); (self.here / 'aihubclient' / 'added.py').unlink()
        self.start(*self.argv()); self.assertEqual((aihub._trial()['state'], self.execs), ('back', []))   # the way back was done, its last word was lost

    @unittest.skipIf(os.name == 'nt', 'the lock is a file only elsewhere')
    def test_a_second_start_is_not_counted(self):
        import fcntl
        self.trial()
        with self.config.with_name('receiver.lock').open('a+') as f:
            fcntl.flock(f.fileno(), fcntl.LOCK_EX)
            for _ in range(6):
                self.start(*self.argv())
            self.assertEqual((self.starts(), self.execs), (0, [])); self.assertFalse(aihub._TRIAL['counted'])
        self.start(*self.argv()); self.assertEqual(self.starts(), 1)

    def test_one_that_got_through_has_more_starts(self):
        self.trial()
        for n in range(1, 11):   # a computer that is switched off a few minutes after each start
            self.start(*self.argv()); self.assertEqual((self.starts(), self.execs), (1, []), n); watch.reached(aihub)
        self.start(*self.argv()); self.assertEqual((aihub._trial()['state'], aihub._trial()['why']), ('back', 'it started 10 times and did not stay'))

    def test_a_stop_an_absent_hub_and_a_refusal_take_the_start_back_once(self):
        self.trial(); self.start(*self.argv()); aihub._trial_uncount(); aihub._trial_uncount(); self.assertEqual(self.starts(), 0)
        for _ in range(6):   # started away from the hub, again and again
            self.start(*self.argv())
            with mock.patch.object(aihub, '_trial_hub', side_effect=[False, False, SystemExit]), mock.patch.object(aihub.time, 'sleep'), contextlib.suppress(SystemExit):
                aihub._trial_watch(self.config, 1500)
        self.assertEqual((self.starts(), self.execs), (0, []))

    def answer(self, code, text):
        try:
            try:
                raise aihub.urllib.error.HTTPError('http://x', code, 'x', {}, io.BytesIO(json.dumps({'error': text}).encode() if text else b'<html>'))
            except aihub.urllib.error.HTTPError as e:
                raise aihub._fail(e) from e
        except RuntimeError as e:
            return e

    def test_which_refusals_count_as_through(self):
        for code, text, through in ((403, 'Guardrail: every agent is paused', True), (401, 'This key is paused because it was not used for a while', True), (403, 'Ann is disabled on this hub', True), (401, 'Authentication required', False),
                                    (403, 'Device fingerprint mismatch: this key belongs to another computer', False), (403, '', False), (400, 'Unknown operation', False), (503, 'Guardrail', False)):
            self.trial(); self.start(*self.argv()); watch.turned_away(aihub, self.answer(code, text)); self.assertEqual((aihub._TRIAL['refused'], self.starts()), (through, 0 if through else 1), text)
        self.trial(); self.start(*self.argv()); looks = [0]

        def look(config):
            looks[0] += 1
            if looks[0] % 12 == 0 and looks[0] < 100:
                watch.turned_away(aihub, self.answer(403, 'Guardrail: every agent is paused'))
            return True
        with mock.patch.object(aihub, '_trial_hub', look), mock.patch.object(aihub.time, 'sleep'), contextlib.redirect_stderr(io.StringIO()):
            aihub._trial_watch(self.config, 1500)
        self.assertEqual((looks[0], aihub._trial()['state']), (96 + 30, 'back'))   # the 25 minutes began again with each refusal, and ran out without one

    def test_a_full_disk_does_not_keep_it_from_starting_nor_from_being_good(self):
        real = open

        def full(path, mode='r', *a, **k):
            if 'w' in mode and '.client-trial' in str(path):
                raise OSError(errno.ENOSPC, 'No space left on device')
            return real(path, mode, *a, **k)
        self.trial()
        with mock.patch('builtins.open', full):
            for n in (1, 2, 3):   # counted all the same: the file is written over in its place
                self.start(*self.argv()); self.assertEqual(self.starts(), n)
            watch.reached(aihub); self.assertTrue(aihub._trial()['reached']); watch._AT[0] -= 700; self.assertTrue(watch.tick(aihub)); self.assertEqual(aihub._trial()['state'], 'good')
        self.trial()
        with mock.patch.object(aihub, '_trial_put', side_effect=OSError(errno.EROFS, 'read-only')):
            self.start(*self.argv()); self.assertEqual(self.starts(), 0); watch.reached(aihub); self.assertTrue(aihub._TRIAL['reached']); watch._AT[0] -= 700; self.assertFalse(watch.tick(aihub))   # said once it can be kept
            with mock.patch.object(aihub, '_trial_hub', return_value=True), mock.patch.object(aihub.time, 'sleep'):
                aihub._trial_watch(self.config, 1500)
        self.assertEqual((aihub._trial()['state'], self.execs), ('trying', [])); self.assertTrue(watch.tick(aihub))

    def test_one_look_each_time_goes_back_too(self):
        self.trial()
        with mock.patch.object(aihub, '_trial_hub', return_value=True):
            for n in (1, 2, 3):
                self.start(*self.argv(), '--once')
            watch.reached(aihub, True); self.assertEqual(self.starts(), 0)
            for n in (1, 2, 3):
                self.start(*self.argv(), '--once'); self.assertEqual((self.starts(), self.execs), (n, []))
            self.start(*self.argv(), '--once'); self.assertEqual((aihub._trial()['state'], len(self.execs)), ('back', 1))

    def test_the_kit_is_left_alone_where_its_owner_said_so(self):
        for by, conf, runs in (('update-round', {'auto_update_kit': False}, 0), ('auto-worker-update', {'auto_update_kit': False}, 0), ('update-round', {}, 1), ('web', {'auto_update_kit': False}, 1)):
            task = {'kind': 'update', 'name': 'kit', 'project': '', 'created_by': by}
            with mock.patch.object(aihub, 'update', return_value=False), mock.patch('aihubclient.receiver.subprocess.run', return_value=subprocess.CompletedProcess([], 0, 'kit', '')) as r:
                status, said = aihub.update_task(task, {'projects': {}, **conf})
            self.assertEqual((status, r.call_count), ('done', runs)); self.assertEqual('left as it is' in said, not runs)


for _n in [n for n in dir(tw.WatchTests) if n.startswith('test_')]:
    setattr(JudgeTests, _n, None)


@unittest.skipIf(os.name == 'nt', 'the processes of this test are ended with POSIX signals')
class RealJudgeTests(tw.RealCopyTests):
    def env(self):
        return {**{k: v for k, v in os.environ.items() if not k.startswith(('AIHUB', 'XDG', 'DBUS', 'DISPLAY', 'WAYLAND'))}, 'HOME': str(self.home), 'PYTHONDONTWRITEBYTECODE': '1'}

    def run_it(self, *more, wait=True):
        argv = [sys.executable, str(self.here / 'aihub.py'), '--config', str(self.config), 'agent', '--interval', '1', *more]
        if wait:
            return subprocess.run(argv, env=self.env(), capture_output=True, text=True, timeout=60, cwd=str(self.home))
        p = subprocess.Popen(argv, env=self.env(), stdout=self.log, stderr=self.log, start_new_session=True, cwd=str(self.home))

        def end():
            with contextlib.suppress(OSError):
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
        self.addCleanup(end); return p

    def version(self):
        return re.search(r"(?m)^CLIENT='([^']+)'", (self.here / 'aihub.py').read_text())[1]

    def state(self):
        f = self.here / '.client-trial' / 'state.json'; return json.loads(f.read_text()) if f.exists() else {}

    def slow(self, seconds=600):
        """The 10 minutes stay long here, so that the trial is still open."""
        real = program

        def prog(v, **c):
            if 'update_watch' in c:
                quick = c['update_watch']; c = {**c, 'update_watch': lambda t: quick(t).replace('GOOD = 1 ', f'GOOD = {seconds} ')}
            return real(v, **c)
        p = mock.patch.object(tw, 'program', prog); p.start(); self.addCleanup(p.stop)

    def test_more_starts_beside_the_one_that_runs(self):
        self.slow(); self.start(program(NEW), wait=60); self.until(lambda: self.said('trying|'))
        for _ in range(4):
            r = self.run_it(); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('already running', r.stderr)
        self.assertEqual((self.version(), self.state()['state'], self.state()['starts']), (NEW, 'trying', 1))

    def test_a_clean_stop_is_no_failure(self):
        self.slow(); p = self.start(program(NEW), wait=60); self.until(lambda: self.said('trying|')); p.terminate(); p.wait(30); self.until(lambda: self.state()['starts'] == 0)
        for _ in range(4):
            n = len(self.hub.heard); p = self.run_it(wait=False); self.until(lambda: len(self.hub.heard) > n); p.terminate(); self.assertEqual(p.wait(30), -signal.SIGTERM); self.assertEqual(self.state()['starts'], 0)
        self.assertEqual((self.version(), self.state()['state'], self.state()['through']), (NEW, 'trying', 0))

    def test_one_that_ends_with_0_goes_back(self):
        self.broken('started 3 times', receiver=lambda t: t.replace(" watch=hub.client_part('update_watch')\n try: return hub.agent_locked", " return None\n watch=hub.client_part('update_watch')\n try: return hub.agent_locked", 1))

    def test_under_a_service_it_ends_with_another_code_than_0(self):
        self.slow(); p = self.start(program(NEW, receiver=lambda t: t + '\n# new\n'), wait=60); self.until(lambda: self.said('trying|')); p.terminate(); p.wait(30); self.until(lambda: self.state()['starts'] == 0)
        f = self.here / 'aihubclient' / 'receiver.py'; f.write_text(f.read_text().replace(" watch=hub.client_part('update_watch')\n try: return hub.agent_locked", " return None\n watch=hub.client_part('update_watch')\n try: return hub.agent_locked", 1))
        self.assertEqual([self.run_it().returncode for _ in range(3)], [1, 1, 1]); self.assertEqual(self.version(), NEW); p = self.run_it(wait=False); self.until(lambda: self.said('back|')); self.is_old()

    def test_every_agent_paused_as_the_new_version_starts(self):
        def often(t):
            return t.replace('time.time()-checked>600', 'time.time()-checked>2')
        self.slow(1); hub = {}; new = program(NEW, receiver=often)

        def reg(info, real=Hub.do_device_register):
            if hub.get('paused') and info['client'] == NEW:
                raise PermissionError('Guardrail: every agent is paused')
            return real(self.hub, info)
        with mock.patch.object(Hub, 'do_device_register', lambda s, info: reg(info)):
            hub['paused'] = True; self.start(new, wait=4); self.until(lambda: self.hub.results and self.version() == NEW); time.sleep(6); self.assertEqual((self.version(), self.state()['state']), (NEW, 'trying'))
            hub['paused'] = False; self.until(lambda: self.said('good|'))

    def test_a_hub_put_back_and_then_forward_again(self):
        """1.98.0 takes the older client that such a hub carries, which knows of no trial; the next one by hand is not judged by it."""
        before = program('aihub-1.97.0'); a, b = before['aihub.py'].index('# ---- A new version on trial'), before['aihub.py'].index("USER_AGENT='AIHub/1.1'")
        before['aihub.py'] = before['aihub.py'][:a] + before['aihub.py'][b:]; before['aihubclient/receiver.py'] = before['aihubclient/receiver.py'].replace('watch.turned_away(hub,e)', 'pass')
        self.start(before, wait=3); self.until(lambda: self.hub.results and self.version() == 'aihub-1.97.0'); time.sleep(1); self.assertEqual(self.state(), {})


for _n in [n for n in dir(tw.RealCopyTests) if n.startswith('test_')]:
    if _n not in RealJudgeTests.__dict__:
        setattr(RealJudgeTests, _n, None)

if __name__ == '__main__':
    unittest.main()
