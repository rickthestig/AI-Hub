"""aihub-1.71.0 (Docker plan priorities 1 and 2): each model route is offered on its own, and the readiness probe reads the images once."""
import contextlib
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from aihubclient import project_worker as pw, worker_images, development as dev, worker_plans as wp


def image(ref, labels=None):
    return dict(Id='sha256:' + ref, RepoTags=[ref], Config=dict(Labels=labels))


class Probe:
    """A fake engine that counts docker calls."""
    def __init__(self, images):
        self.images = images
        self.calls = []

    def docker(self, cli, *args, **kw):
        self.calls.append(args[:2])
        return ''

    def inspect(self, cli, refs, timeout=20):
        self.calls.append(('image', 'inspect'))
        return [i for i in self.images if i['RepoTags'][0] in refs]


class ReadinessRoutes(unittest.TestCase):
    def setUp(self):
        worker_images.forget()
        pw._compose_seen.clear()
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        (self.root/'compose.yaml').write_text('REQUEST_LIMIT')
        (self.root/'gateway.py').write_text('REQUEST_LIMIT')
        self.key = self.root/'key'
        self.key.write_text('k')

    def probe(self, env, images, probe=None):
        probe = probe or Probe(images)
        with contextlib.ExitStack() as st:
            st.enter_context(patch.dict(os.environ, env))
            st.enter_context(patch.object(dev, 'docker_cli', return_value='docker'))
            st.enter_context(patch.object(dev, 'docker', side_effect=probe.docker))
            st.enter_context(patch.object(dev, 'inspect_images', side_effect=probe.inspect))
            return pw.readiness(dict(ready=True, profiles=['base']), str(self.root)), probe

    def base(self):
        return [image(worker_images.WORKER), image('python:3.12-slim-bookworm')]

    def test_deepseek_without_vibe(self):
        result, _ = self.probe(dict(VIBE_KEY_FILE='', DEEPRELAY_KEY_FILE=str(self.key), VIBE_BASE_URL=''), self.base())
        self.assertTrue(result['ready'])
        self.assertEqual(result['models'], [pw.LOW])

    def test_vibe_without_deepseek(self):
        result, _ = self.probe(dict(VIBE_KEY_FILE=str(self.key), DEEPRELAY_KEY_FILE='', VIBE_BASE_URL='https://vibe.example/v1'), self.base())
        self.assertEqual(result['models'], list(pw.MEDIUM))

    def test_vibe_key_without_bridge_or_gateway(self):
        env = dict(VIBE_KEY_FILE=str(self.key), DEEPRELAY_KEY_FILE=str(self.key), VIBE_BASE_URL='')
        self.assertEqual(self.probe(env, self.base())[0]['models'], [pw.LOW])
        worker_images.forget()
        env['VIBE_BASE_URL'] = 'embedded'   # needs aihub-vibe-gateway:1, which is not here
        self.assertEqual(self.probe(env, self.base())[0]['models'], [pw.LOW])
        worker_images.forget()
        self.assertEqual(self.probe(env, self.base() + [image('aihub-vibe-gateway:1')])[0]['models'], [pw.LOW, *pw.MEDIUM])

    def test_no_route_is_not_ready(self):
        result, _ = self.probe(dict(VIBE_KEY_FILE='', DEEPRELAY_KEY_FILE='', VIBE_BASE_URL=''), self.base())
        self.assertFalse(result['ready'])

    def test_missing_worker_image_is_not_ready(self):
        result, _ = self.probe(dict(DEEPRELAY_KEY_FILE=str(self.key)), [image('python:3.12-slim-bookworm')])
        self.assertFalse(result['ready'])

    def test_one_image_read_then_only_ps(self):
        env = dict(VIBE_KEY_FILE=str(self.key), DEEPRELAY_KEY_FILE=str(self.key), VIBE_BASE_URL='https://vibe.example/v1')
        probe = Probe(self.base() + [image(worker_images.PREVIOUS)])
        first, _ = self.probe(env, None, probe)
        self.assertEqual(probe.calls, [('compose', 'version'), ('image', 'inspect'), ('ps', '--filter')])
        probe.calls.clear()
        again, _ = self.probe(env, None, probe)
        self.assertEqual(probe.calls, [('ps', '--filter')])   # was about seven docker calls per probe before aihub-1.71.0
        self.assertEqual(first['models'], again['models'])
        worker_images.forget()   # a rebuild, pull or failed start
        probe.calls.clear()
        self.probe(env, None, probe)
        self.assertIn(('image', 'inspect'), probe.calls)

    def test_missing_image_is_looked_at_again_sooner(self):
        env = dict(DEEPRELAY_KEY_FILE=str(self.key))
        probe = Probe([image('python:3.12-slim-bookworm')])
        clock = [1000.0]
        with patch.object(worker_images.time, 'monotonic', side_effect=lambda: clock[0]):
            self.assertFalse(self.probe(env, None, probe)[0]['ready'])
            probe.images.append(image(worker_images.WORKER))   # built by hand with provision.py
            clock[0] += worker_images.MISSING_FOR + 1
            self.assertTrue(self.probe(env, None, probe)[0]['ready'])
            probe.images.pop()
            clock[0] += worker_images.MISSING_FOR + 1   # present images are kept longer
            self.assertTrue(self.probe(env, None, probe)[0]['ready'])

    def test_worker_tools_and_plan_engines_from_the_one_read(self):
        (self.root/'Dockerfile').write_text('LABEL aihub.worker.tools="3"\n')
        (self.root/'compose.yaml').write_text('REQUEST_LIMIT PLAN_HOME_DIR')
        (self.root/'gateway.py').write_text('REQUEST_LIMIT serve_plan')
        (self.root/'start.mjs').write_text('PLAN_MODELS')
        imgs = [image(worker_images.WORKER, {worker_images.LABEL: '3', wp.LABEL: 'codex'}), image('python:3.12-slim-bookworm')]
        result, _ = self.probe(dict(VIBE_KEY_FILE='', DEEPRELAY_KEY_FILE=''), imgs)
        self.assertEqual(result['models'], [m for m in pw.PLAN_MODELS if wp.engine_of(m) == 'codex'])
        self.assertEqual(result['worker_image'], dict(tools=3, wanted=3, up_to_date=True))

    def test_cache_is_per_engine(self):
        env = dict(DEEPRELAY_KEY_FILE=str(self.key), DOCKER_CONTEXT='one')
        probe = Probe(self.base())
        self.probe(env, None, probe)
        probe.calls.clear()
        env['DOCKER_CONTEXT'] = 'two'
        self.probe(env, None, probe)
        self.assertIn(('image', 'inspect'), probe.calls)


class InspectImages(unittest.TestCase):
    def run_with(self, code, out, err):
        done = subprocess.CompletedProcess([], code, out, err)
        with patch.object(dev.subprocess, 'run', return_value=done):
            return dev.inspect_images('docker', ['a', 'b'])

    def test_keeps_found_images_when_one_is_missing(self):
        self.assertEqual(len(self.run_with(1, '[{"Id": "x", "RepoTags": ["a"]}]', 'Error: No such image: b')), 1)

    def test_none_found(self):
        self.assertEqual(self.run_with(1, '[]', 'Error: No such image: a'), [])

    def test_engine_down_raises(self):
        with self.assertRaises(RuntimeError):
            self.run_with(1, '[]', 'Cannot connect to the Docker daemon')
        with self.assertRaisesRegex(RuntimeError, 'access denied'):
            self.run_with(1, '', 'permission denied while trying to connect')


class Names(unittest.TestCase):
    def test_docker_io_spellings(self):
        worker_images.forget()
        found = [dict(Id='p', RepoTags=['docker.io/library/python:3.12-slim-bookworm'])]
        with patch.object(dev, 'inspect_images', return_value=found):
            self.assertIn('python:3.12-slim-bookworm', worker_images.images_seen('docker', ['python:3.12-slim-bookworm', 'zz']))


if __name__ == '__main__':
    unittest.main()
