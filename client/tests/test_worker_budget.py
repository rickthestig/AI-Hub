"""Client aihub-1.76.0 (Docker plan priorities 4 and 6): the per-computer start budget, the free-memory floor, the fast startup probe and
the probe's measured lag. No Docker, no provider."""
import json
from pathlib import Path
import sys
import tempfile
import time
import types
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import project_worker as pw, worker_budget as wb, worker_timings as wt, development as dev


class Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, s):
        self.t += s


class SettingsTests(unittest.TestCase):
    def test_settings_are_off_unless_set_and_bad_values_count_as_off(self):
        self.assertEqual((wb.start_limit({}), wb.memory_floor({}), wb.prefetch({})), (0, 0, []))
        self.assertEqual(wb.start_limit({'max_parallel_starts': 2}), 2)
        self.assertEqual(wb.start_limit({'max_parallel_starts': 500}), wb.MAX_SLOTS)
        for bad in (-1, '2', 1.5, True, None):
            self.assertEqual(wb.start_limit({'max_parallel_starts': bad}), 0)
            self.assertEqual(wb.memory_floor({'min_free_mb': bad}), 0)
        self.assertEqual(wb.prefetch({'prefetch_profiles': ['node', 'node', 'nope', 3, 'python']}), ['node', 'python'])
        self.assertEqual(wb.prefetch({'prefetch_profiles': 'node'}), [])
        self.assertFalse(wb.env_flag({'fast_health': 'yes'}, 'fast_health'))
        self.assertTrue(wb.env_flag({'fast_health': True}, 'fast_health'))
        self.assertIn('none set', wb.describe({}))
        line = wb.describe({'max_parallel_starts': 1, 'min_free_mb': 2048, 'fast_health': True, 'prefetch_profiles': ['go']})
        for part in ('1 start(s) at once', '2048 MB free', 'fast startup probe', 'prefetch go'):
            self.assertIn(part, line)


class SlotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.stack = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_no_limit_holds_nothing(self):
        with wb.slot(self.stack, 0, wait=0) as waited:
            self.assertEqual(waited, 0.0)
        self.assertFalse((self.stack / wb.SLOTS).exists())

    def test_one_at_a_time_and_released_after_use(self):
        clock = Clock()
        with wb.slot(self.stack, 1, wait=0):
            with self.assertRaises(TimeoutError):
                with wb.slot(self.stack, 1, wait=3, sleep=clock.sleep, clock=clock):
                    pass
            self.assertGreaterEqual(clock.t, 3)
            with wb.slot(self.stack, 2, wait=0) as waited:   # a second slot is free when the limit is two
                self.assertEqual(waited, 0.0)
        with wb.slot(self.stack, 1, wait=0) as waited:   # let go when the first one ended
            self.assertEqual(waited, 0.0)

    def test_a_wait_ends_when_a_slot_comes_free_and_is_measured(self):
        clock = Clock()
        held = wb.slot(self.stack, 1, wait=0)
        held.__enter__()

        def sleep(s):
            clock.sleep(s)
            if clock.t >= 4:
                held.__exit__(None, None, None)
        with wb.slot(self.stack, 1, wait=60, sleep=sleep, clock=clock) as waited:
            self.assertEqual(waited, 4.0)

    def test_a_crashed_holder_lets_go(self):
        (self.stack / wb.SLOTS).mkdir()
        handle = wb._take(self.stack / wb.SLOTS, 1)
        handle.close()   # the process ended without unlocking
        with wb.slot(self.stack, 1, wait=0) as waited:
            self.assertEqual(waited, 0.0)


class MemoryTests(unittest.TestCase):
    def test_reads_mem_available(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'meminfo'
            path.write_text('MemTotal:       16000000 kB\nMemAvailable:    2097152 kB\n')
            self.assertEqual(wb.available_mb(path), 2048)
            self.assertIsNone(wb.available_mb(Path(tmp) / 'missing'))

    def test_waits_for_the_floor_then_gives_up(self):
        clock = Clock()
        self.assertEqual(wb.wait_for_memory(0, read=lambda: 1), 0.0)
        self.assertEqual(wb.wait_for_memory(1000, read=lambda: None), 0.0)   # cannot tell: no wait
        free = iter([500, 600, 1200])
        self.assertEqual(wb.wait_for_memory(1000, read=lambda: next(free), sleep=clock.sleep, clock=clock), 10.0)
        clock = Clock()
        with self.assertRaises(RuntimeError) as e:
            wb.wait_for_memory(1000, wait=30, read=lambda: 400, sleep=clock.sleep, clock=clock)
        self.assertIn('400 MB', str(e.exception))
        self.assertIn('tried again later', str(e.exception))


class ProbeTests(unittest.TestCase):
    def test_api_version(self):
        self.assertEqual(wb.api_version('docker', lambda *a: '1.45\n'), (1, 45))
        def broken(*a):
            raise RuntimeError('no engine')
        self.assertIsNone(wb.api_version('docker', broken))
        self.assertIsNone(wb.api_version('docker', lambda *a: 'odd'))

    def test_fast_health_file_only_changes_the_startup_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = json.loads(wb.fast_health_file(tmp).read_text())
        self.assertEqual(data, {'services': {'opencode': {'healthcheck': {'start_period': '60s', 'start_interval': '500ms'}}}})

    def test_health_lag(self):
        base = time.time() - 100
        iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(t)) + '.%09dZ' % int((t % 1) * 1e9)
        state = {'StartedAt': iso(base), 'Health': {'Log': [
            {'End': iso(base + 3.2), 'ExitCode': 1}, {'End': iso(base + 6.4), 'ExitCode': 0}, {'End': iso(base + 9.6), 'ExitCode': 0}]}}
        to_ready, lag = wb.health_lag(state, base + 8.0)
        self.assertAlmostEqual(to_ready, 6.4, places=1)
        self.assertAlmostEqual(lag, 1.6, places=1)
        self.assertEqual(wb.health_lag({'StartedAt': iso(base), 'Health': {'Log': [{'End': iso(base + 2), 'ExitCode': 1}]}}, base + 3),
                         (None, None))
        self.assertEqual(wb.health_lag(state, base - 50)[1], None)   # Compose "returned" before the check: clock skew, left out
        self.assertEqual(wb.health_lag(None, base), (None, None))
        offset = {'StartedAt': '2026-12-16T20:00:00.5+01:00', 'Health': {'Log': [{'End': '2026-12-16T20:00:02.5+01:00', 'ExitCode': 0}]}}
        self.assertEqual(wb.health_lag(offset, wb._when('2026-12-16T19:00:03.0Z'))[0], 2.0)


class StartTests(unittest.TestCase):
    """project_worker._start with the budget on: the waits and the probe's figures land in the attempt's timing line."""

    def worker(self, tmp, opts, up=(0, '', '')):
        calls = []

        def run(args, deadline):
            calls.append(args)
            return up
        runtime = dict(deadline=time.monotonic() + 3600, name='build-1')
        w = types.SimpleNamespace(hub=MagicMock(), run=run, runtime=runtime, task={'id': 't'}, cli='docker', group='huboctest', root=Path(tmp),
                                  folder=Path(tmp), session='s', opts=opts, probe='fast')
        return w, calls

    def docker(self, started):
        def fake(cli, *args, **kw):
            if args[:2] == ('network', 'inspect'):
                return 'build-1 huboctest-gateway-1 huboctest-opencode-1'
            if args[0] == 'inspect':
                assert args[-1] == 'huboctest-opencode-1'
                iso = lambda t: time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(t))
                return json.dumps({'StartedAt': iso(started), 'Health': {'Log': [{'End': iso(started + 4), 'ExitCode': 0}]}})
            raise AssertionError(args)
        return fake

    def test_start_records_queue_memory_and_probe_figures(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(dev, 'docker', self.docker(int(time.time()) - 6)), \
                patch.object(pw.tasks, '_check_lease', lambda task: None):
            w, calls = self.worker(tmp, {'max_parallel_starts': 1, 'min_free_mb': 1})
            with wt.attempt(MagicMock(CONFIG=None), 'work', 'm') as timer:
                left = pw._start(w)
            self.assertGreater(left, 0)
            self.assertEqual(calls[0][:2], ['up', '-d'])
            self.assertEqual((timer.extra['start_queue'], timer.extra['probe']), (0.0, 'fast'))
            self.assertIn('memory_wait', timer.extra)
            self.assertEqual(timer.extra['to_ready'], 4.0)
            self.assertGreaterEqual(timer.extra['probe_lag'], 0)

    def test_start_waits_for_a_busy_slot_and_says_how_to_change_it(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(pw.tasks, '_check_lease', lambda task: None):
            w, calls = self.worker(tmp, {'max_parallel_starts': 1})
            w.runtime['deadline'] = time.monotonic() + 181   # leaves no time to wait
            with wb.slot(tmp, 1, wait=0):
                with self.assertRaises(RuntimeError) as e:
                    pw._start(w)
            self.assertIn('max_parallel_starts', str(e.exception))
            self.assertEqual(calls, [])

    def test_timing_lines_keep_the_new_figures_and_group_the_fast_probe_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            hub = types.SimpleNamespace(CONFIG=Path(tmp) / 'agent.json')
            for probe, lag in (('default', 2.5), ('fast', 0.4)):
                with wt.attempt(hub, 'work', 'm') as timer:
                    timer.mark('start')
                    timer.extra.update(probe=probe, probe_lag=lag, start_queue=0.0, secret='x')
            rows = wt._lines(Path(tmp) / wt.FILE)
            self.assertNotIn('secret', rows[0])
            groups = wt.summary(rows)
            self.assertEqual(groups[('work', 'warm')]['probe_lag'], (2.5, 2.5))
            self.assertEqual(groups[('work', 'warm, fast probe')]['probe_lag'], (0.4, 0.4))


if __name__ == '__main__':
    unittest.main()
