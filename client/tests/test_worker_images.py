"""Client aihub-1.63.0: the managed image list and the worker image rebuild, against a pretend Docker (no Docker needed)."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import worker_images as wi


class FakeDocker:
    """Images by id, tags pointing at ids; build makes a new id from the Dockerfile's label; run fails when told to."""
    def __init__(self, tags=None, labels=None, build_fails=False, smoke_fails=False):
        self.tags = dict(tags or {})
        self.labels = dict(labels or {})
        self.build_fails, self.smoke_fails = build_fails, smoke_fails
        self.calls = []
        self.count = 0

    def __call__(self, cli, *args, timeout=20):
        self.calls.append(args)
        if args[:2] == ('image', 'inspect'):
            ref = args[-1]
            image = self.tags.get(ref, ref if ref in self.labels else None)
            if image is None:
                raise RuntimeError('Docker image failed: No such image')
            label = self.labels.get(image, '')
            return json.dumps([dict(Id=image, Created='2026-12-15T00:00:00Z', Config=dict(Labels={wi.LABEL: label} if label else None))])
        if args[:2] == ('image', 'rm'):
            if args[2] not in self.tags:
                raise RuntimeError('Docker image failed: No such image')
            del self.tags[args[2]]
            return ''
        if args[0] == 'build':
            if self.build_fails:
                raise RuntimeError('Docker build failed: apt')
            self.count += 1
            image = 'sha256:new%d' % self.count
            text = (Path(args[-1]) / 'Dockerfile').read_text()
            self.labels[image] = '2' if 'aihub.worker.tools="2"' in text else ''
            self.tags[args[args.index('-t') + 1]] = image
            return ''
        if args[0] == 'tag':
            source = self.tags.get(args[1], args[1])
            self.tags[args[2]] = source
            return ''
        if args[0] == 'run':
            self.ran = args
            if self.smoke_fails:
                raise RuntimeError('Docker run failed: uv: not found')
            return ''
        raise AssertionError(args)


def stack(folder, label=True):
    root = Path(folder)
    (root / 'Dockerfile').write_text('FROM node:22-bookworm-slim\n' + ('LABEL aihub.worker.tools="2" \\\n      aihub.worker.tools.list="x"\n' if label else ''))
    (root / 'start.mjs').write_text('//')
    (root / 'aihub-shot').write_text('#!/bin/sh')
    return root


class WorkerImageTests(unittest.TestCase):
    def test_tools_wanted_reads_the_dockerfile_label(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(wi.tools_wanted(stack(tmp)), 2)
            self.assertEqual(wi.tools_wanted(stack(tmp, label=False)), 1)
            self.assertEqual(wi.tools_wanted(Path(tmp) / 'missing'), 0)

    def test_the_real_dockerfile_is_tools_4(self):   # aihub-1.67.0: Codex and Claude Code; aihub-1.78.1: Python 3.12 and 3.13 for uv
        repo = Path(__file__).resolve().parents[2] / 'deploy' / 'opencode'
        if not (repo / 'Dockerfile').is_file():
            self.skipTest('no deploy folder next to the client')
        self.assertEqual(wi.tools_wanted(repo), 4)
        text = (repo / 'Dockerfile').read_text()
        self.assertIn('uv python install 3.12 3.13', text)
        self.assertIn('UV_PYTHON_PREFERENCE=system ', text)   # only-system would hide the 3.12 and 3.13 that uv installed
        self.assertIn('UV_PYTHON_INSTALL_DIR=/opt/uv-python', text.split('ENV ', 1)[1])   # the same folder at work time
        self.assertIn('UV_PYTHON_DOWNLOADS=never', text)
        self.assertIn('!aihub-shot', (repo / '.dockerignore').read_text())   # the 1.121.0 COPY needs it in the build context

    def test_check_asks_for_the_newer_pythons_from_tools_4(self):
        for tools, wanted in ((3, False), (4, True)):
            docker = FakeDocker()
            with patch.object(wi.dev, 'docker', docker):
                wi.smoke('docker', 'img', tools)
            script = docker.ran[-1]
            self.assertIn('codex --version', script)
            self.assertEqual('python3.12 --version' in script, wanted)
            self.assertEqual("uv python find '>=3.12'" in script, wanted)

    def test_inventory_marks_an_old_image_out_of_date(self):
        docker = FakeDocker(tags={wi.WORKER: 'sha256:old', 'python:3.12-slim-bookworm': 'sha256:gw'}, labels={'sha256:old': '', 'sha256:gw': ''})
        with tempfile.TemporaryDirectory() as tmp, patch.object(wi.dev, 'docker', docker):
            out = wi.inventory('docker', stack(tmp))
        self.assertEqual(out['worker'], dict(image=wi.WORKER, present=True, tools=1, wanted=2, up_to_date=False, previous=False))
        rows = {r['image']: r for r in out['images']}
        self.assertTrue(rows['python:3.12-slim-bookworm']['present'])
        self.assertFalse(rows[wi.PREVIOUS]['present'])
        self.assertEqual(rows[wi.WORKER]['tools'], 1)
        self.assertIn('build profile python', [r['role'] for r in out['images']])

    def test_rebuild_keeps_the_working_image_as_previous(self):
        docker = FakeDocker(tags={wi.WORKER: 'sha256:old'}, labels={'sha256:old': ''})
        with tempfile.TemporaryDirectory() as tmp, patch.object(wi.dev, 'docker', docker):
            state = wi.rebuild('docker', stack(tmp), log=lambda line: None)
        self.assertEqual(docker.tags[wi.WORKER], 'sha256:new1')
        self.assertEqual(docker.tags[wi.PREVIOUS], 'sha256:old')
        self.assertNotIn(wi.CANDIDATE, docker.tags)
        self.assertEqual((state['tools'], state['up_to_date'], state['previous']), (2, True, True))
        for flag in ('--network', 'none', '--read-only', '--rm'):
            self.assertIn(flag, docker.ran)   # the check runs like a worker: no network, read-only root

    def test_failed_check_leaves_the_working_image(self):
        docker = FakeDocker(tags={wi.WORKER: 'sha256:old'}, labels={'sha256:old': ''}, smoke_fails=True)
        with tempfile.TemporaryDirectory() as tmp, patch.object(wi.dev, 'docker', docker):
            with self.assertRaisesRegex(RuntimeError, 'unchanged'):
                wi.rebuild('docker', stack(tmp), log=lambda line: None)
        self.assertEqual(docker.tags, {wi.WORKER: 'sha256:old'})

    def test_failed_build_leaves_the_working_image(self):
        docker = FakeDocker(tags={wi.WORKER: 'sha256:old'}, labels={'sha256:old': ''}, build_fails=True)
        with tempfile.TemporaryDirectory() as tmp, patch.object(wi.dev, 'docker', docker):
            with self.assertRaisesRegex(RuntimeError, 'build'):
                wi.rebuild('docker', stack(tmp), log=lambda line: None)
        self.assertEqual(docker.tags, {wi.WORKER: 'sha256:old'})

    def test_rebuild_needs_the_stack_files(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(wi.dev, 'docker', FakeDocker()):
            root = stack(tmp)
            (root / 'aihub-shot').unlink()
            with self.assertRaisesRegex(RuntimeError, 'aihub-shot'):
                wi.rebuild('docker', root, log=lambda line: None)

    def test_rollback_swaps_back(self):
        docker = FakeDocker(tags={wi.WORKER: 'sha256:new', wi.PREVIOUS: 'sha256:old'}, labels={'sha256:new': '2', 'sha256:old': ''})
        with patch.object(wi.dev, 'docker', docker):
            state = wi.rollback('docker', log=lambda line: None)
            self.assertEqual((docker.tags[wi.WORKER], docker.tags[wi.PREVIOUS]), ('sha256:old', 'sha256:new'))
            self.assertEqual(state['tools'], 1)
            docker.tags.pop(wi.PREVIOUS)
            with self.assertRaisesRegex(RuntimeError, 'No earlier'):
                wi.rollback('docker', log=lambda line: None)


if __name__ == '__main__':
    unittest.main()
