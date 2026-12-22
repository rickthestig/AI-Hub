"""aihub-1.71.0 (Docker plan "Measure first"): each worker attempt's steps are timed and its Docker commands counted, with nothing private."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from aihubclient import worker_timings as wt, development as dev


class Timings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.hub = MagicMock()
        self.hub.CONFIG = Path(self.tmp.name) / 'config.json'
        self.addCleanup(wt._where.update, path=None)

    def rows(self):
        return [json.loads(l) for l in (Path(self.tmp.name) / wt.FILE).read_text().splitlines()]

    def test_steps_docker_count_and_cold_then_warm(self):
        for _ in range(2):
            with wt.attempt(self.hub, 'work', 'deeprelay/deepseek-v4.1-flash') as t:
                t.image = 'sha256:abc'
                with patch.object(dev.subprocess, 'run', return_value=MagicMock(returncode=0, stdout='', stderr='')):
                    dev.docker('docker', 'ps')
                    dev.docker('docker', 'network', 'inspect', 'x')
                wt.mark('prepare')
                wt.mark('start')
        first, second = self.rows()
        self.assertEqual(first['docker'], 2)
        self.assertEqual(set(first['steps']), {'prepare', 'start'})
        self.assertTrue(first['cold'])
        self.assertFalse(second['cold'])
        self.assertEqual(first['outcome'], 'ok')
        self.assertEqual(set(first), {'at', 'role', 'model', 'outcome', 'steps', 'total', 'docker', 'image', 'cold'})

    def test_failed_attempt_is_written_and_left_out_of_figures(self):
        with self.assertRaises(RuntimeError), wt.attempt(self.hub, 'review', 'vibe/glm-5.3'):
            raise RuntimeError('stack failed')
        self.assertEqual(self.rows()[0]['outcome'], 'RuntimeError')
        self.assertEqual(wt.summary(self.rows()), {})

    def test_no_count_outside_an_attempt(self):
        wt.counted()   # nothing to count into, nothing written
        self.assertIsNone(wt.current())

    def test_summary_median_and_p95(self):
        rows = [dict(role='work', outcome='ok', cold=False, steps=dict(start=float(i)), total=float(i), docker=10) for i in range(1, 21)]
        rows.append(dict(role='work', outcome='ok', cold=True, steps=dict(start=60.0), total=60.0, docker=12))
        got = wt.summary(rows)
        self.assertEqual(got[('work', 'warm')]['runs'], 20)
        self.assertEqual(got[('work', 'warm')]['start'], (10.5, 19.05))
        self.assertEqual(got[('work', 'cold')]['start'], (60.0, 60.0))

    def test_command_prints_and_clears(self):
        with wt.attempt(self.hub, 'work', 'm'):
            wt.mark('work')
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(wt.main(self.hub, []), 0)
        self.assertIn('work, warm: 1 runs', out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            wt.main(self.hub, ['--clear'])
        self.assertFalse((Path(self.tmp.name) / wt.FILE).exists())

    def test_keeps_the_newest_lines(self):
        with patch.object(wt, 'KEEP', 3):
            for i in range(5):
                with wt.attempt(self.hub, 'work', 'm%d' % i):
                    pass
        self.assertEqual([r['model'] for r in self.rows()], ['m2', 'm3', 'm4'])


if __name__ == '__main__':
    unittest.main()
