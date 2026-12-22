"""Client aihub-1.66.0 (hub 1.136.0): Docker workers keep their stack folder and worker image up to date, against a pretend hub and Docker."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
import unittest
from unittest import mock
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aihubclient import worker_stack as ws
from aihubclient import worker_images as wi
from aihubclient import keep_changes


def sha(data):
    return hashlib.sha256(data).hexdigest()


DOCKERFILE = 'FROM node:22-bookworm-slim\nLABEL aihub.worker.tools="2"\n'


class FakeHub:
    """The hub's worker_stack_files: sends text only for files whose SHA-256 the computer does not already have."""
    def __init__(self, files, auto=True):
        self.files, self.auto = dict(files), auto
        self.calls, self.spawned, self.logs = [], [], []

    def api(self, op, **kw):
        assert op == 'worker_stack_files'
        self.calls.append(kw)
        have = kw.get('have') or {}
        out = {}
        for name, text in self.files.items():
            data = text.encode()
            row = dict(sha256=sha(data), mode=0o755 if name == 'aihub-shot' else 0o644)
            if have.get(name) != row['sha256']:
                row['text'] = text
            out[name] = row
        return dict(version='v' + sha(json.dumps(self.files, sort_keys=True).encode())[:10], image='i', auto=self.auto, files=out)

    def log(self, text):
        self.logs.append(text)

    def receiver_argv(self, *args):
        return ['aihub.py', *args]

    def receiver_spawn(self, argv):
        self.spawned.append(argv)


class FakeDocker:
    """Images by tag; build makes a new image (or fails); ps lists running worker containers; pull does nothing."""
    def __init__(self, present=True, running=(), build_fails=False):
        self.tags = {wi.WORKER: 'sha256:old'} if present else {}
        self.labels = {'sha256:old': '2'}
        self.running, self.build_fails = list(running), build_fails
        self.builds = 0
        self.pulls = []
        self.offline = False      # aihub-1.74.0: every pull fails, as with an unreachable registry
        self.ps_fails = False     # aihub-1.74.0: docker ps fails (the engine did not answer)

    def __call__(self, cli, *args, timeout=20):
        if args[0] == 'ps':
            if self.ps_fails:
                raise RuntimeError('Cannot connect to the Docker daemon')
            return '\n'.join(self.running)
        if args[:2] == ('image', 'inspect'):
            image = self.tags.get(args[-1])
            if not image:
                raise RuntimeError('No such image')
            return json.dumps([dict(Id=image, Created='', Config=dict(Labels={wi.LABEL: self.labels.get(image, '')}))])
        if args[:2] == ('image', 'rm'):
            self.tags.pop(args[2], None)
            return ''
        if args[0] == 'build':
            if self.build_fails:
                raise RuntimeError('Docker build failed: apt')
            self.builds += 1
            image = 'sha256:new%d' % self.builds
            self.labels[image] = '2'
            self.tags[args[args.index('-t') + 1]] = image
            return ''
        if args[0] == 'tag':
            self.tags[args[2]] = self.tags.get(args[1], args[1])
            return ''
        if args[0] == 'run':
            return ''
        if args[0] == 'pull':
            self.pulls.append(args[1])
            if self.offline:
                raise RuntimeError('Error response from daemon: Get "https://registry-1.docker.io/v2/": dial tcp: lookup failed')
            self.tags[args[1]] = 'sha256:pulled%d' % len(self.pulls)
            return ''
        raise AssertionError(args)


def hub_files(**changes):
    files = {'Dockerfile': DOCKERFILE, 'start.mjs': '// start\n', 'aihub-shot': '#!/bin/sh\n', '.dockerignore': '*\n!Dockerfile\n',
             'compose.yaml': 'services:\n  a: 1\n# REQUEST_LIMIT\n', 'gateway.py': 'REQUEST_LIMIT = 1\n', 'no-keys/.keep': ''}
    files.update(changes)
    return files


class WorkerStackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.stack = Path(self.tmp.name) / 'stack'
        self.stack.mkdir()
        self.docker = FakeDocker()
        self.patches = [patch.object(ws.dev, 'docker', self.docker), patch.object(wi.dev, 'docker', self.docker),
                        patch.object(ws.dev, 'docker_cli', lambda: 'docker')]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):   # aihub-1.71.0: ws.dev and wi.dev are one module, so stopping in order left the fake in place
            p.stop()
        self.tmp.cleanup()

    def sync(self, hub, **kw):
        return ws.sync(hub, self.stack, log=lambda *_: None, **kw)

    def test_first_sync_writes_the_files_and_builds_once(self):
        (self.stack / '.env').write_text('SECRET_PATH=/keys\n')
        out = self.sync(FakeHub(hub_files()))
        self.assertEqual(out['state'], 'updated')
        self.assertEqual(out['image'], 'rebuilt')
        self.assertEqual((self.stack / 'compose.yaml').read_text(), hub_files()['compose.yaml'])
        self.assertTrue(os.access(self.stack / 'aihub-shot', os.X_OK))
        self.assertEqual((self.stack / '.env').read_text(), 'SECRET_PATH=/keys\n')   # not the hub's: never touched
        self.assertEqual(self.docker.builds, 1)
        self.assertIn(wi.GATEWAYS[0], self.docker.pulls)
        self.assertFalse((self.stack / ws.LOCK).exists())
        self.assertEqual(ws.report(self.stack)['state'], 'updated')
        again = self.sync(FakeHub(hub_files()))   # nothing changed: no writes, no build
        self.assertEqual((again['state'], again['image']), ('current', 'ok'))
        self.assertEqual(self.docker.builds, 1)

    def test_only_image_files_trigger_a_rebuild(self):
        self.sync(FakeHub(hub_files()))
        out = self.sync(FakeHub(hub_files(**{'compose.yaml': 'services:\n  a: 2\n# REQUEST_LIMIT\n'})))
        self.assertEqual((out['state'], out['image']), ('updated', 'ok'))
        self.assertEqual(self.docker.builds, 1)
        out = self.sync(FakeHub(hub_files(**{'start.mjs': '// start 2\n'})))
        self.assertEqual((out['state'], out['image']), ('updated', 'rebuilt'))
        self.assertEqual(self.docker.builds, 2)
        self.assertEqual(self.docker.tags[wi.PREVIOUS], 'sha256:new1')   # the image it replaced is kept

    def test_changes_made_here_are_kept_and_merged(self):
        base = hub_files(**{'compose.yaml': 'one\ntwo\nthree\nREQUEST_LIMIT\n'})
        self.sync(FakeHub(base))
        (self.stack / 'compose.yaml').write_text('ONE\ntwo\nthree\nREQUEST_LIMIT\n')
        out = self.sync(FakeHub(base))   # hub unchanged: the change here stays
        self.assertEqual(out['state'], 'kept')
        self.assertEqual((self.stack / 'compose.yaml').read_text(), 'ONE\ntwo\nthree\nREQUEST_LIMIT\n')
        out = self.sync(FakeHub(hub_files(**{'compose.yaml': 'one\ntwo\nTHREE\nREQUEST_LIMIT\n'})))
        self.assertEqual(out['state'], 'updated')
        self.assertEqual((self.stack / 'compose.yaml').read_text(), 'ONE\ntwo\nTHREE\nREQUEST_LIMIT\n')

    def test_same_lines_changed_on_both_sides_writes_nothing(self):
        self.sync(FakeHub(hub_files(**{'compose.yaml': 'a\nREQUEST_LIMIT\n'})))
        (self.stack / 'compose.yaml').write_text('mine\nREQUEST_LIMIT\n')
        newer = FakeHub(hub_files(**{'compose.yaml': 'theirs\nREQUEST_LIMIT\n', 'gateway.py': 'REQUEST_LIMIT = 2\n'}))
        out = self.sync(newer)
        self.assertEqual(out['state'], 'failed')
        self.assertIn('compose.yaml', out['note'])
        self.assertEqual((self.stack / 'gateway.py').read_text(), 'REQUEST_LIMIT = 1\n')   # nothing written at all
        out = self.sync(newer, prefer='hub')
        self.assertEqual((self.stack / 'compose.yaml').read_text(), 'theirs\nREQUEST_LIMIT\n')
        saved = list((self.stack / ws.VERSIONS).rglob('compose.yaml'))
        self.assertTrue(any(p.read_text() == 'mine\nREQUEST_LIMIT\n' for p in saved))   # the one it replaced is kept

    def test_nothing_is_written_while_a_worker_runs(self):
        self.sync(FakeHub(hub_files()))
        self.docker.running = ['abc123']
        out = self.sync(FakeHub(hub_files(**{'start.mjs': '// new\n'})))
        self.assertEqual(out['state'], 'busy')
        self.assertEqual((self.stack / 'start.mjs').read_text(), '// start\n')
        self.assertEqual(self.docker.builds, 1)
        self.docker.running = []
        self.assertEqual(self.sync(FakeHub(hub_files(**{'start.mjs': '// new\n'})))['image'], 'rebuilt')

    def test_failed_build_keeps_the_working_image_and_waits(self):
        self.sync(FakeHub(hub_files()))
        self.docker.build_fails = True
        out = self.sync(FakeHub(hub_files(**{'Dockerfile': DOCKERFILE + 'RUN false\n'})))
        self.assertEqual((out['state'], out['image']), ('failed', 'failed'))
        self.assertEqual(self.docker.tags[wi.WORKER], 'sha256:new1')
        again = self.sync(FakeHub(hub_files(**{'Dockerfile': DOCKERFILE + 'RUN false\n'})))
        self.assertEqual(again['image'], 'failed')
        self.assertIn('Trying again later', again['note'])
        later = ws.sync(FakeHub(hub_files(**{'Dockerfile': DOCKERFILE + 'RUN false\n'})), self.stack, log=lambda *_: None,
                        now=lambda: time.time() + ws.BUILD_RETRY + 5)
        self.assertEqual(later['image'], 'failed')   # tried again (and failed again) after the wait

    def test_auto_respects_the_hub_owner(self):
        out = self.sync(FakeHub(hub_files(), auto=False), auto=True)
        self.assertEqual(out['state'], 'off')
        self.assertFalse((self.stack / 'compose.yaml').exists())
        self.assertEqual(self.sync(FakeHub(hub_files(), auto=False))['state'], 'updated')   # by hand it still works

    def test_damaged_or_odd_files_stop_before_writing(self):
        hub = FakeHub(hub_files())
        real = hub.api
        def damaged(op, **kw):
            r = real(op, **kw)
            r['files']['start.mjs']['text'] = 'tampered'
            return r
        hub.api = damaged
        with self.assertRaises(RuntimeError):
            self.sync(hub)
        self.assertFalse((self.stack / 'compose.yaml').exists())
        for bad in ('../x', '/etc/passwd', '.client-base/x', '.aihub-stack-state.json', 'a/../../b', 'a\\b'):
            self.assertFalse(ws.name_ok(bad), bad)
        self.assertTrue(ws.name_ok('no-keys/.keep'))

    def test_have_hashes_mean_only_changed_files_come_down(self):
        self.sync(FakeHub(hub_files()))
        hub = FakeHub(hub_files(**{'start.mjs': '// two\n'}))
        self.sync(hub)
        self.assertEqual(sha(b'// start\n'), hub.calls[0]['have']['start.mjs'])
        self.assertNotIn(ws.STATE, hub.calls[0]['have'])

    def test_wait_unlocked_and_tick(self):
        (self.stack / ws.LOCK).write_text('1')
        slept = []
        self.assertFalse(ws.wait_unlocked(self.stack, seconds=3, sleep=slept.append))
        self.assertEqual(len(slept), 3)
        old = time.time() - ws.LOCK_STALE - 10
        os.utime(self.stack / ws.LOCK, (old, old))
        self.assertTrue(ws.wait_unlocked(self.stack, seconds=3, sleep=slept.append))
        hub = FakeHub(hub_files())
        self.assertTrue(ws.tick(hub, {'opencode_stack': str(self.stack)}))
        self.assertEqual(hub.spawned, [['aihub.py', 'worker-stack', 'update', '--auto']])
        self.assertFalse(ws.tick(hub, {'opencode_stack': str(self.stack), 'stack_updates': False}))
        self.assertFalse(ws.tick(hub, {}))

    # aihub-1.74.0 (hub 1.146.0): Docker plan priority 3, shorter update lag

    def test_busy_host_waits_coalesces_and_starts_after_the_last_task(self):
        self.sync(FakeHub(hub_files()))
        self.docker.running = ['abc', 'def']
        first = self.sync(FakeHub(hub_files(**{'start.mjs': '// two\n'})))
        self.assertEqual((first['state'], first['pending']), ('busy', True))
        self.assertIn('last one finishes', first['note'])
        newer = FakeHub(hub_files(**{'start.mjs': '// three\n'}))
        second = ws.sync(newer, self.stack, log=lambda *_: None, now=lambda: time.time() + 600)
        self.assertEqual(second['waiting_since'], first['waiting_since'])   # the wait began with the first version
        self.assertNotEqual(second['waiting_for'], first['waiting_for'])
        self.assertIn('only that one will be applied', second['note'])
        self.assertEqual((self.stack / 'start.mjs').read_text(), '// start\n')
        self.assertEqual(ws.report(self.stack)['state'], 'busy')
        self.assertNotIn('pending', ws.report(self.stack))   # the hub's report stays as it was
        self.docker.running = ['def']   # one task ended, another still runs
        self.assertFalse(ws.after_task(newer, self.stack))
        self.docker.running = []
        self.assertTrue(ws.after_task(newer, self.stack))
        self.assertEqual(newer.spawned, [['aihub.py', 'worker-stack', 'update', '--auto']])
        out = self.sync(newer)
        self.assertEqual((out['state'], out['image']), ('updated', 'rebuilt'))
        self.assertEqual((self.stack / 'start.mjs').read_text(), '// three\n')   # only the latest version, applied once
        self.assertNotIn('pending', out)
        self.assertFalse(ws.after_task(newer, self.stack))   # nothing waits any more
        self.assertEqual(len(newer.spawned), 1)

    def test_docker_listing_errors_defer_instead_of_assuming_idle(self):
        self.sync(FakeHub(hub_files()))
        self.docker.ps_fails = True
        out = self.sync(FakeHub(hub_files(**{'compose.yaml': 'services:\n  b: 1\n# REQUEST_LIMIT\n'})))
        self.assertEqual((out['state'], out['pending']), ('busy', True))
        self.assertIn('could not list', out['note'])
        self.assertEqual((self.stack / 'compose.yaml').read_text(), hub_files()['compose.yaml'])
        self.assertFalse(ws.after_task(FakeHub(hub_files()), self.stack))   # no answer from Docker: the timer tries again
        self.docker.ps_fails = False
        self.sync(FakeHub(hub_files()))   # back to the hub's files: nothing to write
        self.docker.ps_fails = True
        out = self.sync(FakeHub(hub_files(**{'Dockerfile': DOCKERFILE + '# two\n'})))
        self.assertEqual(out['state'], 'busy')   # the files could not be written either, so no build
        self.assertEqual(self.docker.builds, 1)

    def test_rebuild_waits_when_listing_fails(self):
        self.sync(FakeHub(hub_files()))
        (self.stack / ws.STATE).write_text(json.dumps(dict(ws.read_state(self.stack), built='other')))   # the image is due a rebuild
        self.docker.ps_fails = True
        out = self.sync(FakeHub(hub_files()))
        self.assertEqual((out['state'], out['pending']), ('busy', True))
        self.assertIn('rebuild', out['note'])
        self.assertEqual(self.docker.builds, 1)

    def test_unchanged_deploy_pulls_and_builds_nothing(self):
        self.sync(FakeHub(hub_files()))
        pulls, builds = list(self.docker.pulls), self.docker.builds
        for _ in range(3):
            out = self.sync(FakeHub(hub_files()))
            self.assertEqual((out['state'], out['image']), ('current', 'ok'))
        self.assertEqual((self.docker.pulls, self.docker.builds), (pulls, builds))
        out = self.sync(FakeHub(hub_files(**{'compose.yaml': 'services:\n  a: 3\n# REQUEST_LIMIT\n'})))   # a new version, no image input
        self.assertEqual((out['state'], out['image']), ('updated', 'ok'))
        self.assertEqual(self.docker.builds, builds)
        self.assertEqual(self.docker.pulls[len(pulls):], [wi.GATEWAYS[0]])   # runtime images refreshed once for the new version
        self.assertEqual(set(ws.read_state(self.stack)['runtime']), {wi.GATEWAYS[0]})

    def test_only_profiles_this_computer_has_are_pulled(self):
        self.docker.tags[ws.dev.IMAGES['python']] = 'sha256:py'
        self.sync(FakeHub(hub_files()))
        self.assertIn(ws.dev.IMAGES['python'], self.docker.pulls)
        for name in ('base', 'node', 'java', 'go'):
            self.assertNotIn(ws.dev.IMAGES[name], self.docker.pulls)
        runtime = ws.read_state(self.stack)['runtime']
        self.assertNotEqual(runtime[ws.dev.IMAGES['python']], 'sha256:py')   # tracked apart from the OpenCode inputs
        self.assertNotIn(wi.WORKER, runtime)

    def test_offline_registry_is_reported_and_tried_again_later(self):
        self.docker.offline = True
        out = self.sync(FakeHub(hub_files()))
        self.assertEqual((out['state'], out['image']), ('updated', 'rebuilt'))
        self.assertIn('Could not pull ' + wi.GATEWAYS[0], out['note'])
        self.assertEqual(self.docker.tags[wi.WORKER], 'sha256:new1')   # the worker image still went in
        pulls = len(self.docker.pulls)
        again = self.sync(FakeHub(hub_files()))
        self.assertEqual(len(self.docker.pulls), pulls)   # not before PULL_RETRY
        self.assertIn('Could not pull', again['note'])
        self.docker.offline = False
        later = ws.sync(FakeHub(hub_files()), self.stack, log=lambda *_: None, now=lambda: time.time() + ws.PULL_RETRY + 5)
        self.assertEqual(self.docker.pulls[pulls:], [wi.GATEWAYS[0]])
        self.assertNotIn('Could not pull', later['note'])
        self.assertNotIn('pull_failed', later)

    def test_rollback_to_older_hub_files_rebuilds_and_keeps_the_previous_image(self):
        old = FakeHub(hub_files())
        self.sync(old)
        self.sync(FakeHub(hub_files(**{'start.mjs': '// two\n'})))
        self.assertEqual(self.docker.tags[wi.WORKER], 'sha256:new2')
        out = self.sync(old)   # the hub went back a revision
        self.assertEqual((out['state'], out['image']), ('updated', 'rebuilt'))
        self.assertEqual((self.stack / 'start.mjs').read_text(), '// start\n')
        self.assertEqual(self.docker.tags[wi.PREVIOUS], 'sha256:new2')
        self.assertTrue(list((self.stack / ws.VERSIONS).rglob('start.mjs')))   # the file it replaced is kept
        wi.rollback('docker', self.stack)   # provision.py --rollback puts the image before it back
        self.assertEqual(self.docker.tags[wi.WORKER], 'sha256:new2')

    def test_embedded_vibe_gateway_is_checked_against_its_dockerfile(self):
        self.docker.tags[ws.VIBE] = 'sha256:vibe1'
        first = self.sync(FakeHub(hub_files(**{'Vibe.Dockerfile': 'FROM python:3.12-slim\n'})))
        self.assertNotIn('Vibe', first['note'])
        out = self.sync(FakeHub(hub_files(**{'Vibe.Dockerfile': 'FROM python:3.13-slim\n'})))
        self.assertIn('--build-bridge', out['note'])
        self.assertNotIn(ws.VIBE, self.docker.pulls)   # built from the person's checkout, never pulled
        self.docker.tags[ws.VIBE] = 'sha256:vibe2'   # rebuilt by hand
        self.assertNotIn('Vibe', self.sync(FakeHub(hub_files(**{'Vibe.Dockerfile': 'FROM python:3.13-slim\n'})))['note'])

    def test_one_update_at_a_time(self):
        self.sync(FakeHub(hub_files()))
        (self.stack / ws.RUN_LOCK).write_text('1')
        hub = FakeHub(hub_files(**{'start.mjs': '// two\n'}))
        out = self.sync(hub)
        self.assertTrue(out['joined'])
        self.assertEqual((self.stack / 'start.mjs').read_text(), '// start\n')
        self.assertEqual(ws.read_state(self.stack)['state'], 'updated')   # nothing saved by the run that joined
        self.assertFalse(ws.tick(hub, {'opencode_stack': str(self.stack)}))
        self.assertFalse(ws.name_ok(ws.RUN_LOCK))

    # aihub-1.76.0 (hub 1.148.0): Docker plan priorities 4 and 6

    def test_listed_profiles_are_prefetched_when_missing_and_only_once(self):
        opts = {'prefetch_profiles': ['node', 'unknown']}
        self.sync(FakeHub(hub_files()), opts=opts)
        node = ws.dev.IMAGES['node']
        self.assertEqual(self.docker.pulls.count(node), 1)
        self.assertNotIn(ws.dev.IMAGES['go'], self.docker.pulls)
        self.sync(FakeHub(hub_files()), opts=opts)   # now present, and the stack did not change: no pull
        self.assertEqual(self.docker.pulls.count(node), 1)
        self.assertIn(node, ws.read_state(self.stack)['runtime'])
        del self.docker.tags[node]   # removed by hand: fetched again at the next update
        self.sync(FakeHub(hub_files()), opts=opts)
        self.assertEqual(self.docker.pulls.count(node), 2)

    def test_a_prefetch_that_fails_waits_for_the_retry(self):
        self.docker.offline = True
        out = self.sync(FakeHub(hub_files()), opts={'prefetch_profiles': ['go']})
        self.assertIn('Could not pull', out['note'])
        pulls = len(self.docker.pulls)
        self.sync(FakeHub(hub_files()), opts={'prefetch_profiles': ['go']})
        self.assertEqual(len(self.docker.pulls), pulls)

    def test_pulls_share_the_start_budget(self):
        from aihubclient import worker_budget as wb
        hub = FakeHub(hub_files())
        with mock.patch.object(ws, 'PULL_SLOT_WAIT', 0), wb.slot(self.stack, 1, wait=0):
            out = self.sync(hub, opts={'max_parallel_starts': 1})
        self.assertEqual(self.docker.pulls, [])
        self.assertIn('waited for worker starts', out['note'])
        self.assertNotIn('refreshed', ws.read_state(self.stack))   # so the next update pulls them
        self.sync(hub, opts={'max_parallel_starts': 1})
        self.assertIn(wi.GATEWAYS[0], self.docker.pulls)
        self.assertFalse(ws.name_ok(wb.SLOTS))

    def test_report_is_what_the_hub_accepts(self):
        self.sync(FakeHub(hub_files()))
        r = ws.report(self.stack)
        self.assertEqual(set(r), {'state', 'version', 'at', 'note', 'image'})
        self.assertNotIn('built', r)


if __name__ == '__main__':
    unittest.main()
