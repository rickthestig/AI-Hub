"""Client aihub-1.84.0 (hub 1.167.0): a scheduled test on a pinned revision. Only this computer's own commands for the named check, in a
temporary folder, in a container of the image's digest without network, socket or secrets; a failing test kept apart from an infrastructure
failure and a run past its time limit; commands that changed since the approval are not run. Docker is a fake here."""
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


class FakeHub:
    def __init__(self, files=None):
        self.files = files or {'app.py': 'print(1)\n'}

    def api(self, name, **kw):
        return dict(revision=kw['revision'], manifest={k: 'a' * 64 for k in self.files})

    def valid_hash(self, h):
        return True

    SKIP, safe_name = aihub.SKIP, staticmethod(aihub.safe_name)

    def local_path(self, root, name):
        return Path(root) / name

    def fetch_file(self, project, name, h, revision, dest, caps):
        Path(dest).write_text(self.files[name])

    def command_list(self, value):
        return aihub.command_list(value)


class Run:
    """A fake subprocess.run: docker image inspect answers a digest, docker run answers what the test says."""
    def __init__(self, code=0, out='3 passed', timeout=False, inspect=True):
        self.calls, self.code, self.out, self.timeout, self.inspect = [], code, out, timeout, inspect

    def __call__(self, argv, **kw):
        self.calls.append(argv)
        if argv[:3] == ['docker', 'image', 'inspect']:
            ok = self.inspect or any(a[:2] == ['docker', 'pull'] for a in self.calls)
            return subprocess.CompletedProcess(argv, 0 if ok else 1, '["python@sha256:abc"] sha256:id' if ok else '', '' if ok else 'No such image')
        if argv[:2] == ['docker', 'pull']:
            return subprocess.CompletedProcess(argv, 0, 'pulled', '')
        if argv[:2] == ['docker', 'run']:
            if self.timeout:
                raise subprocess.TimeoutExpired(argv, kw.get('timeout'))
            return subprocess.CompletedProcess(argv, self.code, self.out, '')
        return subprocess.CompletedProcess(argv, 0, '', '')


def result(text):
    line = [l for l in text.splitlines() if l.startswith('Maintenance test: ')][-1]
    return json.loads(line[len('Maintenance test: '):])


class MaintTestTaskTests(unittest.TestCase):
    def setUp(self):
        self.mt = aihub.client_part('maint_tests')
        self.cmds = [['python3', '-m', 'pytest', '-q']]
        self.conf = {'projects': {'p1': {'dir': '/nowhere', 'checks': {'tests': self.cmds}}}}
        which = patch.object(self.mt.shutil, 'which', return_value='/usr/bin/docker')
        which.start(); self.addCleanup(which.stop)

    def job(self, **kw):
        j = dict(run='mtr_1', check='tests', image='python:3.12-slim', network=False, timeout=20, commands='')
        j.update(kw)
        return dict(id='t1', project='p1', revision=7, name=json.dumps(j))

    def test_passes_in_a_container_of_the_digest_without_network_or_socket(self):
        run = Run()
        status, text = self.mt.task(FakeHub(), self.job(), self.conf, run=run)
        self.assertEqual(status, 'done')
        r = result(text)
        self.assertEqual((r['outcome'], r['digest'], r['commands']), ('passed', 'python@sha256:abc', self.mt.commands_fp(self.cmds)))
        line = [c for c in run.calls if c[:2] == ['docker', 'run']][0]
        self.assertIn('python@sha256:abc', line)   # pinned to the digest, not the tag
        self.assertEqual(line[line.index('--network') + 1], 'none')
        self.assertIn('ALL', line); self.assertIn('no-new-privileges', line)
        self.assertFalse(any('docker.sock' in a for a in line))
        self.assertFalse(any(a.startswith('-e') and 'SECRET' in a for a in line))
        self.assertEqual(line[-4:], self.cmds[0])

    def test_a_failing_test_is_not_an_infrastructure_failure(self):
        status, text = self.mt.task(FakeHub(), self.job(), self.conf, run=Run(code=1, out='1 failed'))
        self.assertEqual((status, result(text)['outcome'], result(text)['exit']), ('failed', 'failed', 1))
        status, text = self.mt.task(FakeHub(), self.job(), self.conf, run=Run(code=125, out='docker: Error response from daemon'))
        self.assertEqual(result(text)['outcome'], 'infra')

    def test_a_run_past_its_time_limit_removes_its_container(self):
        run = Run(timeout=True)
        status, text = self.mt.task(FakeHub(), self.job(), self.conf, run=run)
        self.assertEqual(result(text)['outcome'], 'timed_out')
        self.assertTrue(any(c[:3] == ['docker', 'rm', '-f'] for c in run.calls))

    def test_changed_commands_are_not_run_and_a_missing_check_is_skipped(self):
        run = Run()
        status, text = self.mt.task(FakeHub(), self.job(commands='0' * 24), self.conf, run=run)
        self.assertEqual((status, result(text)['outcome']), ('skipped', 'changed'))
        self.assertFalse(any(c[:2] == ['docker', 'run'] for c in run.calls))
        status, text = self.mt.task(FakeHub(), self.job(check='lint'), self.conf, run=run)
        self.assertEqual(result(text)['outcome'], 'skipped')

    def test_an_image_it_lacks_is_pulled_once_and_no_docker_is_an_infrastructure_failure(self):
        run = Run(inspect=False)
        status, text = self.mt.task(FakeHub(), self.job(), self.conf, run=run)
        self.assertEqual(result(text)['outcome'], 'passed')
        self.assertEqual(sum(1 for c in run.calls if c[:2] == ['docker', 'pull']), 1)
        with patch.object(self.mt.shutil, 'which', return_value=None):
            status, text = self.mt.task(FakeHub(), self.job(), self.conf, run=Run())
        self.assertEqual(result(text)['outcome'], 'infra')

    def test_without_an_image_it_runs_in_the_folder_with_a_minimal_environment(self):
        run = Run()
        with patch.dict('os.environ', {'AIHUB_SECRET': 'x'}):
            status, text = self.mt.task(FakeHub(), self.job(image=''), self.conf, run=run)
        self.assertEqual(result(text)['outcome'], 'passed')
        self.assertIn('not isolated', text)

    def test_the_receiver_sends_the_kind_here(self):
        src = (Path(aihub.__file__).resolve().parent / 'aihubclient' / 'receiver.py').read_text()
        self.assertIn("task['kind']=='maint_test'", src)
        self.assertGreaterEqual([int(x) for x in aihub.CLIENT.split('-')[1].split('.')], [1, 84, 0])


if __name__ == '__main__':
    unittest.main()


class DrillTests(unittest.TestCase):
    """Client aihub-1.87.0 (hub 1.172.0): the live demonstration's own check runs only where agent.json allows drills, in a container
    without network, and needs no installed project."""
    def setUp(self):
        self.mt = aihub.client_part('maint_tests')
        which = patch.object(self.mt.shutil, 'which', return_value='/usr/bin/docker')
        which.start(); self.addCleanup(which.stop)

    def job(self, **kw):
        j = dict(run='mtr_9', check='aihub-drill', image='python:3.12-slim', network=False, timeout=20, commands='')
        j.update(kw)
        return dict(id='t9', project='demo', revision=2, name=json.dumps(j))

    def test_runs_the_unit_tests_only_where_drills_are_allowed(self):
        run = Run(code=1, out='FAILED (failures=1)')
        status, text = self.mt.task(FakeHub(), self.job(), {'projects': {}, 'allow_drills': True}, run=run)
        self.assertEqual(result(text)['outcome'], 'failed')
        line = [c for c in run.calls if c[:2] == ['docker', 'run']][0]
        self.assertEqual(line[-4:], ['python3', '-m', 'unittest', '-q'])
        self.assertEqual(line[line.index('--network') + 1], 'none')
        for conf in ({'projects': {}}, {'projects': {}, 'allow_drills': 'yes'}):
            run = Run()
            status, text = self.mt.task(FakeHub(), self.job(), conf, run=run)
            self.assertEqual(result(text)['outcome'], 'skipped')
            self.assertIn('allow_drills', text)
            self.assertFalse(run.calls)
        for kw in (dict(image=''), dict(network=True)):
            status, text = self.mt.task(FakeHub(), self.job(**kw), {'projects': {}, 'allow_drills': True}, run=Run())
            self.assertEqual(result(text)['outcome'], 'skipped')


class FixtureTests(unittest.TestCase):
    """Client aihub-1.88.0 (hub 1.186.0): a fixture instance's services start on an internal network with their own volumes, the test runs on
    that network, the services stop afterwards, and a cleanup removes only fixture volumes."""
    VOL = 'aihub-fx-0123456789-db'

    def setUp(self):
        self.mt = aihub.client_part('maint_tests')
        which = patch.object(self.mt.shutil, 'which', return_value='/usr/bin/docker')
        which.start(); self.addCleanup(which.stop)
        self.conf = {'projects': {'p1': {'checks': {'tests': [['python3', '-m', 'unittest']]}}}}

    def job(self, services):
        j = dict(run='mtr_7', check='tests', image='python:3.12-slim', network=False, timeout=20, commands='',
                 fixture=dict(instance='fx_0123456789', services=services))
        return dict(id='t7', project='p1', revision=3, name=json.dumps(j))

    def test_services_on_an_internal_network_then_stopped(self):
        run = Run()
        svc = [dict(name='db', image='postgres:16', env={'POSTGRES_PASSWORD': 'synthetic'}, data_path='/var/lib/postgresql/data', volume=self.VOL)]
        status, text = self.mt.task(FakeHub(), self.job(svc), self.conf, run=run)
        self.assertEqual(result(text)['outcome'], 'passed')
        calls = run.calls
        net = [c for c in calls if c[:3] == ['docker', 'network', 'create']][0]
        self.assertIn('--internal', net)
        svc_run = [c for c in calls if c[:3] == ['docker', 'run', '-d']][0]
        self.assertIn(f'{self.VOL}:/var/lib/postgresql/data', svc_run)
        self.assertNotIn('-p', svc_run); self.assertNotIn('--privileged', svc_run)
        test_run = [c for c in calls if c[:2] == ['docker', 'run'] and '-d' not in c][0]
        self.assertEqual(test_run[test_run.index('--network') + 1], net[-1])
        self.assertTrue(any(c[:3] == ['docker', 'rm', '-f'] for c in calls[calls.index(test_run):]))
        self.assertTrue(any(c[:3] == ['docker', 'network', 'rm'] for c in calls))

    def test_refuses_what_is_not_a_fixture_service(self):
        for bad in (dict(name='db', image='postgres:16', volume='/etc', data_path='/data'),
                    dict(name='db', image='postgres:16', volume=self.VOL, data_path='/etc/shadow'),
                    dict(name='db', image='postgres:16', volume=self.VOL, data_path='/data', env={'bad key': 'x'})):
            run = Run()
            status, text = self.mt.task(FakeHub(), self.job([bad]), self.conf, run=run)
            self.assertEqual(result(text)['outcome'], 'infra')
            self.assertFalse([c for c in run.calls if c[:3] == ['docker', 'run', '-d']])

    def test_cleanup_removes_only_fixture_volumes(self):
        run = Run()
        status, text = self.mt.cleanup_task(None, dict(name=json.dumps(dict(volumes=[self.VOL]))), {}, run=run)
        self.assertEqual(status, 'done'); self.assertEqual(run.calls, [['docker', 'volume', 'rm', '-f', self.VOL]])
        run = Run()
        status, text = self.mt.cleanup_task(None, dict(name=json.dumps(dict(volumes=[self.VOL, 'postgres-data']))), {}, run=run)
        self.assertEqual(status, 'failed'); self.assertFalse(run.calls)
