"""aihub-1.70.2 (hub 1.140.2): Move to review pressed after the agent's own run had ended. Before, nothing acted on the steer while the
client checked, reviewed (the advisory OpenCode review, a second full run) or staged the work, so the pop-up showed it as with the computer
and the task stayed Underway until all of that ended. No network or Docker: the hub is a stand-in and the reviewer a small Python program."""
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import project_worker as pw, task_live, tasks

REVIEWER = [sys.executable, '-c', 'import time\nfor i in range(400):\n print("finding", i, flush=True); time.sleep(0.05)\n']


class Hub:
    def __init__(self):
        self.calls, self.lock = [], threading.Lock()

    def api(self, op, _retries=True, _timeout=60, **args):
        with self.lock:
            self.calls.append((op, args))
        return {'steers': [], 'pause_hours': 2}

    def results(self):
        with self.lock:
            return {d['id']: d for _, a in self.calls for d in a.get('done') or []}

    def text(self):
        with self.lock:
            return ''.join(a.get('chunk', '') for _, a in self.calls)

    def secrets_in(self, text):
        return set()

    def log(self, text):
        pass


def _press(live, sid, kind='wrap', **more):
    with live.lock:
        live.steers.append(dict(id=sid, kind=kind, **more))


class ReviewWrapTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.folder = Path(d.name)
        self.task = {'id': 'bt_rw1', 'from_device': 'web', 'project': 'p1', 'prompt': 'Add the search page.'}
        for name in ('_check_lease',):
            p = patch.object(tasks, name, lambda *a, **k: None); p.start(); self.addCleanup(p.stop)

    def _execute(self, hub, run, opts=None):
        with patch.object(pw, '_run_falling_back', side_effect=run), patch('aihubclient.hub_patch.split', return_value=[]), \
                patch.object(pw, '_stage', side_effect=lambda h, t, rev, label, edits, report, checked: ({'id': 'prop_1'}, report)):
            return pw.execute(hub, self.task, self.folder, dict(opts or {}, opencode_review='medium'))

    def test_a_press_waiting_when_the_agent_finishes_skips_the_review(self):
        hub, runs = Hub(), []
        with task_live.watch(hub, self.task) as live:
            def run(h, t, folder, opts, review=None):
                runs.append(review)
                if review is not None:
                    raise AssertionError('the advisory review ran after Move to review')
                _press(live, 'st_1')   # pressed while the agent's own run was ending
                return 'Work done.', 'diff --git a/x b/x\n', 7
            out = self._execute(hub, run)
        self.assertEqual(runs, [None])
        self.assertIn('Staged prop_1', out)
        self.assertIn('skipped: a person moved the task to review', out)
        self.assertEqual(hub.results()['st_1']['result'], 'done')

    def test_a_press_after_the_agent_was_stopped_by_it_skips_the_review_too(self):
        hub = Hub()
        with task_live.watch(hub, self.task) as live:
            def run(h, t, folder, opts, review=None):
                if review is not None:
                    raise AssertionError('the advisory review ran after Move to review')
                live.wrapped = True   # the wrap stopped the agent's own run (task_live.run)
                return 'Work so far.', 'diff --git a/x b/x\n', 7
            out = self._execute(hub, run)
        self.assertIn('skipped', out)

    @unittest.skipIf(sys.platform == 'win32', 'process groups')
    def test_a_press_during_the_review_stops_it_and_stages_the_work(self):
        hub, took = Hub(), []
        with task_live.watch(hub, self.task) as live:
            def run(h, t, folder, opts, review=None):
                if review is None:
                    return 'Work done.', 'diff --git a/x b/x\n', 7
                rl = task_live.review_live(t['id'])   # what project_worker._work gives an advisory review
                self.assertIsNotNone(rl)
                _press(live, 'st_n', 'nudge', text='also add tests')   # not for the reviewer: waits, answered at the end
                threading.Timer(0.4, _press, (live, 'st_2')).start()
                started = time.monotonic()
                code, answer, _ = task_live.run(lambda note, so_far: REVIEWER, folder, 1, None, rl)
                took.append(time.monotonic() - started)
                self.assertEqual(code, 0)
                return 'OpenCode m | source revision 7\n' + answer, '', 7
            out = self._execute(hub, run)
        self.assertLess(took[0], 15)
        self.assertIn('Independent review (advisory) stopped', out)
        self.assertNotIn('finding 1', out)   # the reviewer's unfinished findings are left out
        self.assertTrue(live.review_stopped)
        self.assertFalse(live.wrapped)   # the agent's own run was not wrapped
        results = hub.results()
        self.assertEqual(results['st_2']['result'], 'done')
        self.assertEqual(results['st_n']['result'], 'failed')
        self.assertNotIn('finding 1', hub.text())   # the reviewer's output is not shown as the agent's
        self.assertIn('independent review stopped', hub.text())

    def test_a_review_with_no_press_reports_as_before(self):
        hub = Hub()
        with task_live.watch(hub, self.task):
            def run(h, t, folder, opts, review=None):
                return ('Work done.', 'diff --git a/x b/x\n', 7) if review is None else ('OpenCode m | source revision 7\nLooks right.', '', 7)
            out = self._execute(hub, run)
        self.assertIn('Independent review (advisory)\nOpenCode m', out)
        self.assertNotIn('skipped', out)

    def test_steers_left_at_the_end_are_answered(self):
        hub = Hub()
        with task_live.watch(hub, self.task) as live:
            _press(live, 'st_w')
            _press(live, 'st_p', 'pause')
        results = hub.results()
        self.assertEqual(results['st_w']['result'], 'done')
        self.assertEqual(results['st_p']['result'], 'failed')
        hub = Hub()
        with self.assertRaises(RuntimeError):
            with task_live.watch(hub, dict(self.task, id='bt_rw2')) as live:
                _press(live, 'st_x')
                raise RuntimeError('the run failed')
        self.assertEqual(hub.results()['st_x']['result'], 'failed')

    def test_take_kinds_leaves_the_other_steers(self):
        live = task_live.Live(Hub(), 'bt_rw3')
        for sid, kind in (('a', 'nudge'), ('b', 'wrap'), ('c', 'pause'), ('d', 'takeover')):
            _press(live, sid, kind)
        self.assertEqual([s['id'] for s in task_live.ReviewLive(live).take()], ['b', 'c'])
        self.assertEqual([s['id'] for s in live.take()], ['a', 'd'])
        self.assertIsNone(task_live.review_live('bt_none'))


if __name__ == '__main__':
    unittest.main()
