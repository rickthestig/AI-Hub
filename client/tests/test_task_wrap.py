"""aihub-1.65.0 (hub 1.134.0): Move to review. The wrap steer stops the agent and hands back what it has so far as a finished run
(aihubclient/task_live.py), and a Docker OpenCode worker that had not written its patch yet gets one made from its checkout
(aihubclient/worker_wrap.py). No network: the hub is a stand-in."""
import hashlib
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import hub_patch, task_live, worker_wrap
from tests.test_task_live import Hub, SLOW, _later


class OldHub(Hub):
    """A hub older than 1.134.0: prompt_handoff_live takes no can."""
    def api(self, op, _retries=True, _timeout=60, **args):
        if 'can' in args:
            raise RuntimeError("HTTP 400: prompt_handoff_live() got an unexpected keyword argument 'can'")
        return super().api(op, _retries, _timeout, **args)


class WrapTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.folder = Path(d.name)

    def test_the_client_says_it_can_wrap_up(self):
        hub = Hub(); live = task_live.Live(hub, 'bt_1')
        live.write('x\n'); live.flush()
        self.assertEqual(hub.calls[-1][1]['can'], ['wrap', 'price'])
        from aihubclient import run_cost   # aihub-1.97.0: it can start counting, until it is known that this agent cannot be counted
        live.meter = run_cost.Meter(hub, {'id': 'bt_1'}, live); live.flush()
        self.assertEqual(hub.calls[-1][1]['can'], ['wrap', 'price', 'count'])
        with live.meter.during(None):
            live.flush()
        self.assertEqual(hub.calls[-1][1]['can'], ['wrap', 'price'])

    def test_an_older_hub_gets_the_call_without_it(self):
        hub = OldHub(); live = task_live.Live(hub, 'bt_2')
        live.write('kept\n'); live.result('s0', 'done'); live.flush()
        self.assertEqual(live.can, []); self.assertFalse(live.off); self.assertEqual(hub.calls, [])
        live.flush()
        self.assertNotIn('can', hub.calls[-1][1]); self.assertEqual(hub.calls[-1][1]['chunk'], 'kept\n')
        self.assertEqual(hub.results(), [{'id': 's0', 'result': 'done', 'detail': ''}])

    @unittest.skipIf(sys.platform == 'win32', 'process groups')
    def test_wrap_stops_the_agent_and_answers_with_what_it_has(self):
        hub = Hub(); live = task_live.Live(hub, 'bt_3')
        _later(hub, live, {'id': 'w1', 'kind': 'wrap'}, 0.5)
        started = time.monotonic()
        code, out, _ = task_live.run(lambda note, so_far: SLOW, self.folder, 1, None, live)
        live.flush(final=True)
        self.assertLess(time.monotonic() - started, 15)
        self.assertEqual(code, 0); self.assertTrue(live.wrapped)
        self.assertIn('line 0', out); self.assertIn('stopped this run early to move it to review', out)
        self.assertNotIn('line 399', out)
        self.assertEqual({d['id']: d['result'] for d in hub.results()}, {'w1': 'done'})


class _FakeHub:
    def __init__(self, originals):
        self.originals = originals   # name -> bytes

    @staticmethod
    def sha256_file(p):
        return hashlib.sha256(Path(p).read_bytes()).hexdigest()

    def fetch_file(self, project, name, digest, revision, dest, caps):
        Path(dest).write_bytes(self.originals[name])


class CheckoutPatchTests(unittest.TestCase):
    def test_a_patch_of_the_checkout_that_hub_patch_takes(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        src = Path(d.name)
        orig = {'a.py': b'one\ntwo\nthree\n', 'gone.txt': b'bye\n', 'same.md': b'same\n', 'tail.txt': b'no newline', 'pic.bin': b'\x00\x01'}
        for n, b in orig.items():
            (src / n).write_bytes(b)
        files = {n: hashlib.sha256(b).hexdigest() for n, b in orig.items()}
        (src / 'a.py').write_bytes(b'one\nTWO\nthree\n')
        (src / 'gone.txt').unlink()
        (src / 'tail.txt').write_bytes(b'no newline, still')
        (src / 'new.py').write_bytes(b'print(1)\n')
        (src / 'empty.py').write_bytes(b'')
        (src / 'pic.bin').write_bytes(b'\x00\x02')
        (src / '__pycache__').mkdir(); (src / '__pycache__' / 'a.cpython.pyc').write_bytes(b'\x00junk')
        (src / 'node_modules' / 'x').mkdir(parents=True); (src / 'node_modules' / 'x' / 'i.js').write_bytes(b'x\n')
        patch, left = worker_wrap.checkout_patch(_FakeHub(orig), 'p', 7, files, src)
        edits = {e['path']: e for e in hub_patch.split(patch)}
        self.assertEqual(set(edits), {'a.py', 'gone.txt', 'tail.txt', 'new.py'})
        self.assertIn('pic.bin (binary or too big)', left); self.assertIn('empty.py (an empty new file)', left)
        self.assertNotIn('same.md', patch); self.assertNotIn('node_modules', patch); self.assertNotIn('__pycache__', patch)

    def test_nothing_changed(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        src = Path(d.name); (src / 'a.py').write_bytes(b'x\n')
        self.assertEqual(worker_wrap.checkout_patch(_FakeHub({}), 'p', 1, {'a.py': hashlib.sha256(b'x\n').hexdigest()}, src), ('', []))


if __name__ == '__main__':
    unittest.main()
