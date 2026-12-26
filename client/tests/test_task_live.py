"""aihub-1.60.0: watch and steer (aihubclient/task_live.py; hub 1.122.0, hubstore/board_live.py). No network: the hub is a stand-in, and the
agent is a small Python program."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import task_live
from aihubclient.task_lease import _LeaseLost

SLOW = [sys.executable, '-c', 'import time,sys\nfor i in range(400):\n print("line",i,flush=True); time.sleep(0.05)\n']
QUICK = [sys.executable, '-c', 'print("hello"); print("bye")']


class Hub:
    def __init__(self, unknown=False):
        self.calls, self.queue, self.unknown, self.lock = [], [], unknown, threading.Lock()

    def api(self, op, _retries=True, _timeout=60, **args):
        if self.unknown:
            raise RuntimeError('Unknown op: ' + op)
        with self.lock:
            self.calls.append((op, args))
            steers, self.queue = self.queue, []
        return {'steers': steers, 'watching': True, 'every': 2, 'pause_hours': 2}

    def text(self):
        return ''.join(a.get('chunk', '') for _, a in self.calls)

    def results(self):
        return [d for _, a in self.calls for d in a.get('done') or []]


def _later(hub, live, steer, after):
    def go():
        time.sleep(after)
        with hub.lock:
            hub.queue.append(steer)
        live.flush()
    threading.Thread(target=go, daemon=True).start()


class TaskLiveTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.folder = Path(d.name)

    def test_only_board_tasks_are_watched(self):
        with task_live.watch(Hub(), {'id': 'x', 'from_device': 'pc-1'}) as live:
            self.assertIsNone(live)
            self.assertIsNone(task_live.current('x'))

    def test_output_reaches_the_hub_and_the_run_answers_as_before(self):
        hub = Hub()
        with task_live.watch(hub, {'id': 'bt_1', 'from_device': 'web'}) as live:
            self.assertIs(task_live.current('bt_1'), live)
            code, out, err = task_live.run(lambda note, so_far: QUICK, self.folder, 1, None, live)
        self.assertEqual((code, out), (0, 'hello\nbye\n'))
        self.assertIn('hello\nbye\n', hub.text())
        self.assertEqual(hub.calls[-1][1]['state'], 'ended')
        self.assertIsNone(task_live.current('bt_1'))

    def test_an_older_hub_turns_it_off(self):
        hub = Hub(unknown=True)
        with task_live.watch(hub, {'id': 'bt_2', 'from_device': 'web'}) as live:
            live.write('x\n'); live.flush()
            self.assertTrue(live.off)
            code, out, _ = task_live.run(lambda note, so_far: QUICK, self.folder, 1, None, live)
        self.assertEqual(code, 0)

    def test_a_partial_line_waits_for_its_end(self):
        live = task_live.Live(Hub(), 'bt_3')
        live.write('whole\npart')
        self.assertEqual(live._piece(False)[0], 'whole\n')
        self.assertEqual(live._piece(True)[0], 'part')

    @unittest.skipIf(sys.platform == 'win32', 'process groups')
    def test_pause_resume_and_a_nudge_that_carries_the_run_on(self):
        hub = Hub()
        argvs = []
        def argv_for(note, so_far):
            argvs.append(note)
            return SLOW if note is None else QUICK
        live = task_live.Live(hub, 'bt_4')
        _later(hub, live, {'id': 's1', 'kind': 'pause'}, 0.4)
        _later(hub, live, {'id': 's2', 'kind': 'resume'}, 1.0)
        _later(hub, live, {'id': 's3', 'kind': 'nudge', 'text': 'use tabs'}, 1.6)
        code, out, _ = task_live.run(argv_for, self.folder, 1, None, live)
        live.flush(final=True)
        self.assertEqual((code, out), (0, 'hello\nbye\n'))
        self.assertEqual(argvs, [None, 'use tabs'])
        self.assertEqual({d['id']: d['result'] for d in hub.results()}, {'s1': 'done', 's2': 'done', 's3': 'done'})

    @unittest.skipIf(sys.platform == 'win32', 'process groups')
    def test_take_over_stops_it_and_raises(self):
        hub = Hub()
        live = task_live.Live(hub, 'bt_5')
        _later(hub, live, {'id': 's9', 'kind': 'takeover'}, 0.4)
        started = time.monotonic()
        with self.assertRaises(task_live.TakenOver) as caught:
            task_live.run(lambda note, so_far: SLOW, self.folder, 1, None, live)
        self.assertIsInstance(caught.exception, _LeaseLost)
        self.assertLess(time.monotonic() - started, 15)
        done = hub.results()
        self.assertEqual(done[-1]['result'], 'taken_over')
        self.assertIn('aihub.py task takeover --id bt_5', done[-1]['detail'])

    @unittest.skipIf(sys.platform == 'win32', 'process groups')
    def test_a_paused_run_ends_once_the_hub_gave_the_work_up(self):
        for why in ('That prompt handoff is not yours to report on', 'Task lease expired or revoked'):
            for text in ('', 'circle'):
                with self.subTest(why, text=text):
                    hub, gone = Hub(), []
                    def api(op, _hub=hub.api, **kw):
                        if kw.get('state') == 'paused':
                            gone.append(op)
                            raise RuntimeError(why)
                        return _hub(op, **kw)
                    hub.api = api
                    live = task_live.Live(hub, 'bt_7')
                    _later(hub, live, {'id': 's1', 'kind': 'pause', 'text': text}, 0.3)
                    pids = []
                    def start(note, so_far): return [sys.executable, '-c', 'import os, time; print(os.getpid(), flush=True); time.sleep(60)']
                    beat = threading.Thread(target=lambda: [time.sleep(0.2) or live.flush() for _ in range(20) if not gone], daemon=True); beat.start()
                    began = time.monotonic()
                    with self.assertRaises(_LeaseLost):
                        task_live.run(start, self.folder, 1, None, live)
                    self.assertLess(time.monotonic() - began, 30); beat.join(20)
                    task_live.settle(live, False); self.assertEqual([d for d in live.done if not d['id']], [])

    def test_a_running_one_goes_on_when_the_hub_refuses_a_call(self):
        hub = Hub(); hub.api = lambda op, **kw: (_ for _ in ()).throw(RuntimeError('That prompt handoff is not yours to report on'))
        live = task_live.Live(hub, 'bt_8'); live.flush(); self.assertEqual(live.steers, [])   # as before: its answer is refused, and stays here

    def test_a_docker_worker_refuses_a_nudge(self):
        hub = Hub()
        live = task_live.Live(hub, 'bt_6')
        controls = task_live.DockerControls(lambda args: (0, '', ''))
        _later(hub, live, {'id': 's1', 'kind': 'nudge', 'text': 'hi'}, 0.3)
        code, _, _ = task_live.run(lambda note, so_far: [sys.executable, '-c', 'import time; time.sleep(1.2)'], self.folder, 1, None, live, controls)
        live.flush(final=True)
        self.assertEqual(code, 0)
        self.assertEqual(hub.results()[0]['result'], 'failed')
        self.assertIn('take over', hub.results()[0]['detail'])

    def test_continue_argv_shapes(self):
        class MS:
            @staticmethod
            def headless_argv(spec, entry, prompt):
                return [spec['bin']] + [prompt if a == '{prompt}' else a for a in spec['headless']]
        claude = {'bin': 'claude', 'headless': ['-p', '{prompt}'], 'continue_': ['--continue']}
        opencode = {'bin': 'opencode', 'headless': ['run', '--auto', '{prompt}'], 'continue_': ['--continue']}
        codex = {'bin': 'codex', 'headless': ['exec', '{prompt}'], 'continue_': ['resume', '--last']}
        self.assertEqual(task_live.continue_argv(MS, claude, {}, 'n')[:2], ['claude', '--continue'])
        self.assertEqual(task_live.continue_argv(MS, opencode, {}, 'n')[:3], ['opencode', 'run', '--continue'])
        fresh = task_live.continue_argv(MS, codex, {}, 'n', 'printed so far')
        self.assertEqual(fresh[:2], ['codex', 'exec'])
        self.assertIn('printed so far', fresh[2])


if __name__ == '__main__':
    unittest.main()
