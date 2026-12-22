"""aihub-1.59.0: screenshots for the board's UI review (aihubclient/worker_shots.py; hub 1.121.0). No network: the hub is a stand-in."""
import base64
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import worker_shots

PNG = b'\x89PNG\r\n\x1a\n' + b'\x00' * 20


class Hub:
    def __init__(self, answers=None, fail=None):
        self.calls = []; self.answers = answers or {}; self.fail = fail; self.lines = []

    def api(self, op, _retries=True, _timeout=60, **args):
        self.calls.append((op, args))
        if self.fail:
            raise RuntimeError(self.fail)
        return self.answers.get(op, {})

    def log(self, text):
        self.lines.append(text)


class WorkerShotsTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory(); self.addCleanup(d.cleanup)
        self.root = Path(d.name); self.folder = self.root / 'task'; self.folder.mkdir()

    def shots(self, where, names):
        (where / 'shots').mkdir(parents=True, exist_ok=True)
        for n in names:
            (where / 'shots' / n).write_bytes(PNG)
        return where / 'shots'

    def test_only_pictures_with_the_hubs_names_are_sent(self):
        s = self.shots(self.folder, ['before-home.png', 'after-home.png', 'notes.txt', 'after-Home.png', 'before-x.svg'])
        (s / 'after-big.png').write_bytes(b'\x00' * (worker_shots.SHOT_MAX + 1))
        (s / 'after-empty.png').write_bytes(b'')
        if hasattr(os, 'symlink'):
            os.symlink(self.root / 'secret', s / 'after-link.png'); (self.root / 'secret').write_bytes(PNG)
        hub = Hub()
        self.assertEqual(worker_shots.send(hub, 'ph_1', self.folder), 2)
        self.assertEqual([a['name'] for _, a in hub.calls], ['after-home.png', 'before-home.png'])
        self.assertEqual({op for op, _ in hub.calls}, {'board_shot_put'})
        self.assertEqual(base64.b64decode(hub.calls[0][1]['data']), PNG); self.assertEqual(hub.calls[0][1]['handoff_id'], 'ph_1')

    def test_at_most_eight_and_nothing_without_a_folder(self):
        self.assertEqual(worker_shots.send(Hub(), 'ph_1', self.folder), 0)
        self.shots(self.folder, [f'after-p{i}.png' for i in range(12)])
        self.assertEqual(worker_shots.send(Hub(), 'ph_1', self.folder), worker_shots.SHOTS_MAX)

    def test_a_hub_without_pictures_stops_after_one_try_and_fails_nothing(self):
        self.shots(self.folder, ['before-a.png', 'after-a.png'])
        hub = Hub(fail='Unknown op board_shot_put')
        self.assertEqual(worker_shots.send(hub, 'ph_1', self.folder), 0)
        self.assertEqual(len(hub.calls), 1); self.assertIn('not sent', hub.lines[0])

    def test_keep_copies_a_docker_workers_pictures_out_of_its_output_folder(self):
        out = self.root / 'out'; out.mkdir(); self.shots(out, ['after-home.png', 'readme.md'])
        self.assertEqual(worker_shots.keep(out, self.folder), 1)
        self.assertEqual(sorted(p.name for p in (self.folder / 'shots').iterdir()), ['after-home.png'])
        self.assertEqual(worker_shots.keep(self.root / 'none', self.folder), 0)

    def test_a_reviewer_gets_the_pictures_only_when_its_prompt_lists_them(self):
        good = base64.b64encode(PNG).decode()
        hub = Hub({'board_shots_for_review': {'shots': [
            {'name': 'task-1-before-home.png', 'mime': 'image/png', 'data': good},
            {'name': '../escape.png', 'data': good},
            {'name': 'after-home.png', 'data': '***'}]}})
        self.assertEqual(worker_shots.fetch(hub, 'ph_2', self.folder, 'Review this'), 0); self.assertEqual(hub.calls, [])
        self.assertEqual(worker_shots.fetch(hub, 'ph_2', self.folder, worker_shots.MARK + ': pictures'), 1)
        self.assertEqual([p.name for p in (self.folder / 'shots').iterdir()], ['task-1-before-home.png'])
        self.assertFalse((self.root / 'escape.png').exists())
        self.assertEqual(worker_shots.fetch(Hub(fail='Unknown op'), 'ph_2', self.folder, worker_shots.MARK), 0)

    def test_the_hub_and_client_agree_on_the_mark(self):
        text = (Path(__file__).resolve().parents[2] / 'hubstore' / 'board_shots.py').read_text(encoding='utf-8')
        self.assertIn(f"SHOTS_MARK='{worker_shots.MARK}'", text)


if __name__ == '__main__':
    unittest.main()
