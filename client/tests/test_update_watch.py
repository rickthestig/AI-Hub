"""A client that updates itself and watches over it (client aihub-1.98.0, aihubclient/update_watch.py, the guard at the top of aihub.py). The first class runs a
real copy of the client in a folder of its own against a small hub on 127.0.0.1: it takes a newer version from it, and puts itself back when that one is broken."""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

CLIENT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CLIENT))
import aihub  # noqa: E402
from aihubclient import receiver, update_watch as watch  # noqa: E402

OLD, NEW = 'aihub-1.98.0', 'aihub-9.0.0'


def program(version, **changes):
    """{name: text} of this client as another version. changes: file (dots for slashes) -> function(text)."""
    out = {n: (CLIENT / n).read_text(encoding='utf-8') for n in aihub.UPDATE_FILES}
    out.update({f.relative_to(CLIENT).as_posix(): f.read_text(encoding='utf-8') for f in (CLIENT / 'aihubclient').rglob('*.py')})
    out['aihub.py'] = re.sub(r"(?m)^CLIENT='[^']+'", f"CLIENT='{version}'", out['aihub.py'])
    out['aihubclient/cli.py'] = out['aihubclient/cli.py'].replace('max(5, args.interval)', 'args.interval')   # not to wait for its looks here
    for name, change in changes.items():
        name = {'aihub': 'aihub.py'}.get(name, f'aihubclient/{name}.py'); text = change(out[name])
        assert text != out[name], name
        out[name] = text
    return out


class Hub:
    """What the receiver needs of a hub, and nothing else: every other operation is unknown, as on an older hub."""

    def __init__(self, files, version=NEW):
        hub = self; self.files = files; self.version = version; self.heard = []; self.tasks = []; self.results = []; self.lock = threading.Lock()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, code, value):
                data = json.dumps(value).encode(); self.send_response(code); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)

            def do_GET(self):
                self.answer(200, {'ok': True})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers['Content-Length']))); got = getattr(hub, 'do_' + body['op'], None)
                try:
                    self.answer(200, got(**body['args'])) if got else self.answer(400, {'error': 'Unknown operation'})
                except PermissionError as e:
                    self.answer(403, {'error': str(e)})
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler); self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_address[1]}'

    def close(self):
        self.server.shutdown(); self.server.server_close()

    def _in(self, info):
        with self.lock:
            self.heard.append((info['client'], info.get('update', '')))

    def do_device_register(self, info):
        self._in(info); out = {'id': 'k', 'label': 'pc', 'enrolled': True, 'latest_client': self.version}
        return dict(out, update='A newer AI Hub client is available') if info['client'] != self.version else out

    def do_device_enroll(self, info):
        return {'id': 'k', 'label': 'pc', 'computer': {'id': 'pc-1', 'name': 'pc', 'clients': []}}

    def do_tasks_claim(self, **k):
        with self.lock:
            out, self.tasks = self.tasks, []
        return out

    def do_tasks_report(self, task_id, status, result=''):
        self.results.append((status, result)); return {'reported': True}

    def do_client_files(self, have=None):
        out = {}
        for n, text in self.files.items():
            digest = hashlib.sha256(text.encode()).hexdigest(); out[n] = {'sha256': digest} if (have or {}).get(n) == digest else {'sha256': digest, 'text': text}
        return {'client': self.version, 'files': out}


@unittest.skipIf(os.name == 'nt', 'the processes of this test are ended with POSIX signals')
class RealCopyTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(ignore_cleanup_errors=True); self.addCleanup(d.cleanup); self.home = Path(d.name).resolve(); self.here = self.home / 'ai-hub'

    def put(self, wait=3, **agent):
        quick = lambda t: t.replace('WAIT = 1500 ', f'WAIT = {wait} ').replace('GOOD = 600 ', 'GOOD = 1 ').replace('PAUSE = 30 ', 'PAUSE = .1 ')
        self.old = program(OLD, update_watch=quick)
        for name, text in self.old.items():
            (self.here / name).parent.mkdir(parents=True, exist_ok=True); (self.here / name).write_text(text, encoding='utf-8')
        self.config = self.home / 'conf' / 'config.json'; self.config.parent.mkdir()
        self.config.write_text(json.dumps({'url': self.hub.url, 'token': 'aih_test', 'enrolled': 1, 'integrations': []}))
        (self.config.parent / 'agent.json').write_text(json.dumps({'projects': {}, 'alerts': {'mode': 'off'}, **agent}))

    def start(self, new, task=True, **k):
        self.hub = Hub(new); self.addCleanup(self.hub.close); self.put(**k)
        if task:
            self.hub.tasks.append({'id': 't1', 'kind': 'update', 'name': '', 'project': '', 'revision': None, 'created_by': 'update-round'})
        env = {k: v for k, v in os.environ.items() if not k.startswith(('AIHUB', 'XDG', 'DBUS', 'DISPLAY', 'WAYLAND'))}
        self.log = (self.home / 'log').open('w+'); self.addCleanup(self.log.close)
        p = subprocess.Popen([sys.executable, str(self.here / 'aihub.py'), '--config', str(self.config), 'agent', '--interval', '1'], env={**env, 'HOME': str(self.home), 'PYTHONDONTWRITEBYTECODE': '1'},
                             stdout=self.log, stderr=self.log, start_new_session=True, cwd=str(self.home))

        def end():
            with contextlib.suppress(OSError):
                os.killpg(p.pid, signal.SIGKILL)
            p.wait()
        self.addCleanup(end); return p

    def until(self, what, seconds=90):
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if what():
                return
            time.sleep(.1)
        self.fail('it did not come to that: ' + repr(self.hub.heard) + (self.home / 'log').read_text()[-3000:])

    def said(self, start):
        return [v for c, v in list(self.hub.heard) if v.startswith(start)]

    def is_old(self):
        for name, text in self.old.items():
            self.assertEqual((self.here / name).read_text(encoding='utf-8'), text, name)

    def test_it_takes_the_new_version_and_says_that_it_works(self):
        p = self.start(program(NEW)); self.until(lambda: self.said(f'good|{NEW}|{OLD}|'))
        self.assertEqual(self.hub.results[0][0], 'done'); self.assertIn(f"CLIENT='{NEW}'", (self.here / 'aihub.py').read_text()); self.assertTrue(self.said(f'trying|{NEW}|'))
        self.assertIsNone(p.poll())   # nothing starts it again here, so the old process stays as the keeper of the new one
        p.terminate(); p.wait(30)
        n = len(self.hub.heard); lock = (self.config.parent / 'receiver.lock').open('a+')
        import fcntl
        self.addCleanup(lock.close)

        def free():
            try:
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB); return True
            except OSError:
                return False
        self.until(free); self.assertEqual(len(self.hub.heard), n)   # who ends the keeper ends the receiver

    def broken(self, why, **changes):
        p = self.start(program(NEW, **changes)); self.until(lambda: self.said('back|')); self.is_old(); self.assertIsNone(p.poll())
        got = self.said('back|')[0].split('|', 4); self.assertEqual(got[1:3], [NEW, OLD]); self.assertRegex(got[4], why)
        self.assertEqual({c for c, _ in self.hub.heard}, {OLD}); return p

    def test_one_that_raises_at_import_goes_back(self):
        self.broken('started 3 times', aihub=lambda t: t.replace('\nif __name__==\'__main__\':\n try: main()', '\nraise ValueError("broken on purpose")\nif __name__==\'__main__\':\n try: main()'))

    def test_one_whose_receiver_cannot_be_loaded_goes_back(self):
        self.broken('started 3 times', receiver=lambda t: t.replace('import contextlib\n', 'import contextlib, there_is_no_such_module\n', 1))

    def test_one_that_starts_but_cannot_reach_the_hub_goes_back(self):
        self.broken('did not reach the hub', aihub=lambda t: re.sub(r'(?m)^def api\(op,.*$', lambda m: m.group(0) + "\n raise RuntimeError('broken on purpose')", t, count=1))

    def test_auto_update_does_not_take_the_same_version_again(self):
        self.start(program(NEW, receiver=lambda t: 'raise ValueError("broken on purpose")\n' + t), task=False, auto_update=True, auto_update_kit=False)
        self.until(lambda: self.said('back|')); n = len(self.hub.heard)
        (self.home / 'log').read_text(); time.sleep(3); self.is_old(); self.assertEqual([c for c, _ in self.hub.heard[n:]], [OLD] * len(self.hub.heard[n:]))


@unittest.skipIf(os.name == 'nt', 'what it does there is in the keeper: a program does not become another one')
class WatchTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup); self.here = Path(d.name).resolve() / 'ai-hub'; self.here.mkdir(); self.config = self.here.parent / 'config.json'
        self.config.write_text(json.dumps({'url': 'http://127.0.0.1:9', 'token': 'x'})); self.logged = []; self.fresh(); self.addCleanup(self.fresh)
        self.patch('__file__', str(self.here / 'aihub.py')); self.patch('CONFIG', self.config); self.patch('AGENT_CONFIG', self.config.with_name('agent.json')); self.patch('CLIENT', NEW)
        self.patch('log', lambda *a: self.logged.append(' '.join(map(str, a))))
        (self.here / 'aihub.py').write_text(f"CLIENT='{NEW}'\n"); (self.here / 'aihubclient').mkdir()
        old = self.here / '.client-versions' / OLD; (old / 'aihubclient').mkdir(parents=True); (old / 'aihub.py').write_text(f"CLIENT='{OLD}'\n"); (old / 'aihubclient' / 'x.py').write_text('old = 1\n')
        self.execs = []
        for p in (mock.patch.object(os, 'execv', lambda *a: self.execs.append(a)), mock.patch.dict(os.environ)):
            p.start(); self.addCleanup(p.stop)
        os.environ.pop(watch.KEPT, None)

    def patch(self, name, value):
        p = mock.patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)

    def fresh(self):
        """This process has seen no trial yet."""
        watch._AT[:] = [None, 0]; aihub._TRIAL.update(counted=False, reached=False, refused=False, leave=False)

    def put(self, name, text):
        f = self.here / name; f.parent.mkdir(parents=True, exist_ok=True); f.write_text(text); return aihub._digest(f)

    def trial(self, **more):
        """As install_whole leaves it: a version on trial, with a file that the one before did not have."""
        aihub._trial_forget(); self.put('.client-base/aihub.py', 'as the hub sent it now\n'); self.put('.client-trial/base/aihub.py', 'as the hub sent it before\n')
        new = {'aihub.py': self.put('aihub.py', f"CLIENT='{NEW}'\n"), 'aihubclient/x.py': self.put('aihubclient/x.py', 'new = 1\n'), 'aihubclient/added.py': self.put('aihubclient/added.py', 'new = 2\n')}
        old = {n: aihub._digest(self.here / '.client-versions' / OLD / n) for n in new}
        aihub._trial_put({**dict(state='trying', version=NEW, was=OLD, at=int(time.time()), why='', old=old, new=new, base='base'), **watch.opened(self.config), **more})

    def start(self, *argv):
        self.fresh()
        with mock.patch.object(aihub, '_trial_watch'), mock.patch.object(aihub, '_trial_ends'), mock.patch.object(sys, 'argv', ['aihub.py', *argv]), contextlib.redirect_stderr(io.StringIO()):
            aihub._trial_start(list(argv))

    def test_the_fourth_start_brings_the_version_before_back_with_what_the_hub_sent_before(self):
        self.trial(); argv = ['--config', str(self.config), 'agent', '--interval', '30']
        for n in (1, 2, 3):
            self.start(*argv); self.assertEqual((watch.read(self.here)['starts'], self.execs), (n, []))
        self.start(*argv); s = watch.read(self.here); self.assertEqual((s['state'], s['why']), ('back', 'it started 3 times and did not stay'))
        self.assertIn(OLD, (self.here / 'aihub.py').read_text()); self.assertEqual((self.here / 'aihubclient' / 'x.py').read_text(), 'old = 1\n'); self.assertFalse((self.here / 'aihubclient' / 'added.py').exists())
        self.assertEqual((self.here / '.client-base' / 'aihub.py').read_text(), 'as the hub sent it before\n'); self.assertEqual(self.execs[0][1][1:], ['aihub.py', *argv])
        self.patch('CLIENT', OLD); self.assertTrue(watch.said(aihub).startswith(f'back|{NEW}|{OLD}|')); self.assertTrue(watch.refused(aihub, NEW)); self.assertFalse(watch.refused(aihub, 'aihub-9.0.1'))
        self.start(*argv); self.assertEqual(len(self.execs), 1)   # told once, and the old program is no trial

    def test_only_the_receiver_on_trial_is_counted(self):
        self.trial()
        for argv in (['whoami'], ['agent', '--once'], ['install', 'agent'], ['--config', str(self.config) + '2', 'agent']):
            self.start(*argv)
        self.assertEqual(watch.read(self.here)['starts'], 0); self.start('--config=' + str(self.config), 'agent', '--background'); self.assertEqual(watch.read(self.here)['starts'], 1)

    def test_without_the_old_files_nothing_is_touched(self):
        self.trial(); shutil.rmtree(self.here / '.client-versions'); self.assertFalse(aihub.trial_back('x')); self.assertIn(NEW, (self.here / 'aihub.py').read_text()); self.assertEqual(self.execs, [])

    def test_a_hub_that_is_away_does_not_count_against_the_client(self):
        self.trial(); answers = iter([False] * 200 + [True] * 30)
        with mock.patch.object(aihub, '_trial_hub', lambda config: next(answers)), mock.patch.object(aihub.time, 'sleep'), contextlib.redirect_stderr(io.StringIO()):
            aihub._trial_watch(self.config, 1800)
        self.assertEqual(watch.read(self.here)['why'], 'it did not reach the hub, which answers'); self.assertIsNone(next(answers, None))

    def test_the_address_answers_or_not(self):
        hub = Hub({}); self.config.write_text(json.dumps({'url': hub.url})); self.assertTrue(aihub._trial_hub(self.config)); hub.close(); self.assertFalse(aihub._trial_hub(self.config))
        for code, answers in ((404, True), (401, True), (502, False), (503, False)):
            with mock.patch.object(aihub.urllib.request, 'urlopen', side_effect=aihub.urllib.error.HTTPError('http://x', code, 'x', {}, io.BytesIO())):
                self.assertEqual(aihub._trial_hub(self.config), answers, code)

    def test_ten_minutes_without_a_fault_and_the_third_fault(self):
        self.trial(); self.assertFalse(watch.tick(aihub)); watch.reached(aihub); self.assertTrue(watch.read(self.here)['reached']); self.assertFalse(watch.tick(aihub))
        watch._AT[0] -= 599 - 100; watch.fault(aihub, KeyError('x')); watch._AT[0] -= 500; self.assertFalse(watch.tick(aihub))   # the 10 minutes began again
        watch._AT[0] -= 200; self.assertTrue(watch.tick(aihub)); self.assertTrue(watch.said(aihub).startswith(f'good|{NEW}|')); self.assertFalse((self.here / '.client-trial' / 'base').exists())
        for _ in range(4):
            watch.fault(aihub, ValueError('later faults are the log\'s'))
        self.assertEqual(self.execs, []); self.trial(); watch.reached(aihub)
        with contextlib.redirect_stderr(io.StringIO()):
            for _ in range(3):
                watch.fault(aihub, TypeError('bad\ncall'))
        self.assertEqual(watch.read(self.here)['why'], 'it failed 3 times: bad call'); self.assertEqual(len(self.execs), 1)

    def test_a_receiver_started_for_one_look_each_time(self):
        self.trial(); watch.reached(aihub, True); self.assertEqual(watch.read(self.here)['state'], 'trying')
        self.trial(at=time.time() - 700); watch.reached(aihub, True); self.assertEqual(watch.read(self.here)['state'], 'good')

    def test_what_the_hub_is_told_fits_and_names_a_refusal(self):
        self.trial(why='a|b' * 200); self.patch('CGROUP_FILE', Path('/none')); info = aihub.device_info(); self.assertLessEqual(len(info['update']), 200); self.assertEqual(len(info['update'].split('|')), 5)
        self.assertNotIn('updates', info); aihub.AGENT_CONFIG.write_text(json.dumps({'projects': {}, 'remote_update': False})); self.assertEqual(aihub.device_info()['updates'], 'off')

    def test_never_an_older_one_by_itself(self):
        answer = {'client': 'aihub-1.0.0', 'files': {'aihub.py': {'sha256': 'x', 'text': 'x'}}}
        with mock.patch.object(aihub, 'api', return_value=answer), contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertFalse(aihub.update(restart=False, trial=True, newer=True))
        self.assertIn('older client', out.getvalue())

    def test_an_update_by_hand_ends_the_trial(self):
        self.trial(); text = f"CLIENT='{OLD}x'\n"; answer = {'client': 'x', 'files': {'aihub.py': {'sha256': hashlib.sha256(text.encode()).hexdigest(), 'text': text}}}
        with mock.patch.object(aihub, 'api', return_value=answer), contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(aihub.update(restart=False, prefer='hub'))
        self.assertEqual(watch.read(self.here), {})

    def test_the_task_starts_a_program_anew_that_was_replaced_on_disk(self):
        task = {'kind': 'update', 'name': '', 'project': '', 'created_by': 'auto-worker-update'}
        with mock.patch.object(aihub, 'update', return_value=False) as up:
            aihub.update_task(task, {'projects': {}}); self.assertFalse(task['restart']); up.assert_called_once_with(restart=False, trial=True, newer=True)
            (self.here / 'aihub.py').write_text("CLIENT='aihub-9.1.0'\n"); aihub.update_task(task, {'projects': {}}); self.assertTrue(task['restart'])


class KeeperTests(unittest.TestCase):
    """Who starts the receiver again: systemd where it is its service, else the old process."""

    def test_a_service_becomes_the_new_program_and_anything_else_gives_the_lock_free(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / 'cgroup'; f.write_text('0::/user.slice/app.slice/aihub-agent.service\n')
            with mock.patch.object(aihub, 'CGROUP_FILE', f), mock.patch.object(receiver.sys, 'platform', 'linux'), mock.patch.object(receiver.os, 'execv') as execv:
                with self.assertRaises(watch.Again):   # execv does not come back; here it does
                    aihub.start_anew()
                execv.assert_called_once(); f.write_text('0::/user.slice/session.scope\n')
                with self.assertRaises(watch.Again):
                    aihub.start_anew()
                execv.assert_called_once(); f.write_text('0::/x/aihub-agent.service\n')
            with mock.patch.object(aihub, 'CGROUP_FILE', f), mock.patch.object(receiver.sys, 'platform', 'win32'), mock.patch.object(receiver.os, 'execv') as execv:
                with self.assertRaises(watch.Again):
                    aihub.start_anew()
                execv.assert_not_called()

    def test_under_a_keeper_it_ends_with_the_agreed_code(self):
        with mock.patch.object(aihub, 'agent_locked', side_effect=watch.Again), mock.patch.object(watch, 'keep', return_value=0) as keep:
            with mock.patch.dict(os.environ, {watch.KEPT: str(os.getppid())}), self.assertRaises(SystemExit) as e:
                receiver.agent(aihub)
            self.assertEqual(e.exception.code, 75); keep.assert_not_called()
            with mock.patch.dict(os.environ, {watch.KEPT: '1' if os.getppid() != 1 else '2'}), self.assertRaises(SystemExit):
                receiver.agent(aihub)
            keep.assert_called_once()

    def test_the_keeper_starts_it_again_only_when_asked_or_while_on_trial(self):
        with tempfile.TemporaryDirectory() as d:
            here = Path(d); n = here / 'n'; ran = lambda: len(n.read_text().split())
            code = f"import sys,pathlib;p=pathlib.Path({str(n)!r});k=len(p.read_text().split()) if p.exists() else 0;p.write_text('x '*(k+1));sys.exit([75,75,3][min(k,2)])"
            with mock.patch.object(aihub, '__file__', str(here / 'aihub.py')), mock.patch.object(aihub, 'log'), mock.patch.object(watch, 'PAUSE', 0), mock.patch('signal.signal'):
                self.assertEqual(watch.keep(aihub, [sys.executable, '-c', code]), 3); self.assertEqual(ran(), 3)
                n.unlink(); reads = []
                with mock.patch.object(watch, 'read', lambda h: reads.append(1) or {'state': 'trying' if len(reads) < 3 else 'back'}):
                    self.assertEqual(watch.keep(aihub, [sys.executable, '-c', code]), 3)
                self.assertEqual(ran(), 5)


if __name__ == '__main__':
    unittest.main()
