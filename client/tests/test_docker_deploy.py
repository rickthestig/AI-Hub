"""Client aihub-1.78.0 (hub 1.153.0): Docker deploy targets on the receiver. A deploy_setup task is refused until this computer's owner
allows Docker deploys; a sync of a project in a Docker stack deploys when the revision that went live differs, even with nothing new to
pull; `aihub.py deploys docker on|off` writes agent.json. No Docker engine is used."""
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import aihub


class DockerDeployReceiverTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        for name, value in (('CONFIG', base / 'config.json'), ('AGENT_CONFIG', base / 'agent.json')):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        self.root = (base / 'proj').resolve(); (self.root / '.aihub').mkdir(parents=True)
        aihub.save(self.root / '.aihub' / 'state.json', {'project': 'p1', 'revision': 5, 'manifest': {}})
        self.dd = aihub.client_part('docker_deploy')

    def conf(self, allowed=True):
        c = {'projects': {'p1': {'dir': str(self.root), 'docker_stack': {'stack': 'p1', 'mode': 'new'}}}}
        if allowed:
            c['deploys'] = {'docker': True}
        aihub.save(aihub.AGENT_CONFIG, c)
        return c

    def test_setup_refused_until_allowed(self):
        status, out = aihub.handle_task({'id': 't', 'kind': 'deploy_setup', 'name': 'new', 'project': 'p1', 'revision': None}, self.conf(False))
        self.assertEqual(status, 'skipped'); self.assertIn('aihub.py deploys docker on', out)

    def test_sync_deploys_when_not_live_yet(self):
        conf = self.conf()
        with patch.object(aihub, 'pull') as pull, patch.object(self.dd, 'deploy', return_value=(True, 'live')) as dep:
            status, out = aihub.handle_task({'id': 't', 'kind': 'sync', 'name': '', 'project': 'p1', 'revision': 5}, conf)
        self.assertEqual(status, 'done'); self.assertIn('live', out)
        pull.assert_called_once(); dep.assert_called_once()
        self.assertEqual(dep.call_args[0][4], 5)

    def test_sync_skips_when_already_live(self):
        conf = self.conf()
        (self.root / '.aihub' / 'docker-deployed').write_text('5')
        with patch.object(aihub, 'pull') as pull, patch.object(self.dd, 'deploy') as dep:
            status, out = aihub.handle_task({'id': 't', 'kind': 'sync', 'name': '', 'project': 'p1', 'revision': 5}, conf)
        self.assertEqual((status, out), ('done', 'Already at revision 5'))
        pull.assert_not_called(); dep.assert_not_called()

    def test_failed_deploy_fails_the_task(self):
        conf = self.conf()
        with patch.object(aihub, 'pull'), patch.object(self.dd, 'deploy', return_value=(False, 'refused')):
            status, out = aihub.handle_task({'id': 't', 'kind': 'sync', 'name': '', 'project': 'p1', 'revision': 5}, conf)
        self.assertEqual(status, 'failed'); self.assertIn('refused', out)

    def test_deploy_refused_when_turned_off(self):
        self.conf(False)
        ok, out = self.dd.deploy(aihub, self.root, {'docker_stack': {'stack': 'p1', 'mode': 'new'}}, 'p1', 5)
        self.assertFalse(ok); self.assertIn('off', out)

    def test_on_and_off_write_agent_json(self):
        self.conf(False)
        with patch.object(self.dd, 'report', return_value=None), contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.dd.main(aihub, ['docker', 'on']), 0)
            self.assertIs(json.loads(aihub.AGENT_CONFIG.read_text())['deploys']['docker'], True)
            self.assertEqual(self.dd.main(aihub, ['docker', 'off']), 0)
        conf = json.loads(aihub.AGENT_CONFIG.read_text())
        self.assertIs(conf['deploys']['docker'], False); self.assertIn('p1', conf['projects'])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(self.dd.main(aihub, ['docker', 'maybe']), 2)

    def test_report_asks_then_sends_only_when_told(self):
        calls = []
        def api(op, **kw):
            calls.append(kw); return {'look_now': len(calls) == 1}
        self.conf()
        with patch.object(aihub, 'api', side_effect=api), patch.object(self.dd.shutil, 'which', return_value='/usr/bin/docker'), \
             patch.object(self.dd, 'look', return_value={'docker': True, 'allowed': True, 'stacks': []}):
            self.dd._ASKED[0] = 0.0
            self.assertEqual(self.dd.report(aihub), {'docker': True, 'allowed': True, 'stacks': []})
            self.assertIsNone(self.dd.report(aihub))   # asked a moment ago: waits
        self.assertEqual(len(calls), 2); self.assertIn('found', calls[1])


class DeployFullyReadyTests(unittest.TestCase):
    """aihub-1.79.0 (hub 1.153.2): a deploy leaves the project ready to use: files readable to the images, the project's own containers
    moved out of an earlier stack, readiness checks after the start, and the services' log lines when it fails."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        for name, value in (('CONFIG', base / 'config.json'), ('AGENT_CONFIG', base / 'agent.json')):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        self.deploys = (base / 'aihub-deploys').resolve()
        self.root = self.deploys / 'p1'
        (self.root / '.aihub').mkdir(parents=True)
        (self.root / 'deploy').mkdir()
        (self.root / 'deploy' / 'compose.yaml').write_text('services: {}\n')
        aihub.save(aihub.AGENT_CONFIG, {'deploys': {'docker': True, 'docker_dir': str(self.deploys)},
                                        'projects': {'p1': {'dir': str(self.root), 'docker_stack': {'stack': 'p1', 'mode': 'new'}}}})
        self.dd = aihub.client_part('docker_deploy')
        self.calls = []

    def fake(self, up_rc=0, check_rc=0, old=()):
        def docker(args, timeout=60, env=None, cwd=None):
            self.calls.append(list(args))
            out, rc = '', 0
            if args[:1] == ['ps'] and any(a.startswith('label=') for a in args):
                out = ''.join(f"{cid}\t{stack}\t{name}\trunning\n" for cid, stack, name in old)
            elif args[:1] == ['inspect'] and 'Mounts' in ' '.join(args):
                out = 'old_data\n'
            elif 'up' in args and '--build' in args:
                rc = up_rc
            elif 'run' in args:
                rc = check_rc
            return aihub.subprocess.CompletedProcess(['docker', *args], rc, out, '')
        return docker

    def run_deploy(self, **kw):
        with patch.object(self.dd, '_docker', side_effect=self.fake(**kw)), \
             patch.object(self.dd, 'check_all', return_value=(['web'], ['ready-check'], [])), \
             patch.object(aihub, 'secret_env', return_value=({}, [])):
            return self.dd.deploy(aihub, self.root, {'docker_stack': {'stack': 'p1', 'mode': 'new'}}, 'p1', 7)

    def has(self, *words):
        return [c for c in self.calls if all(w in c for w in words)]

    def test_split_finds_checks_by_label(self):
        cfg = {'services': {'web': {}, 'ready-check': {'labels': {'io.aihub.check': 'true'}}, 'b': {'labels': ['io.aihub.check=1']}}}
        self.assertEqual(self.dd.split(cfg), (['web'], ['b', 'ready-check']))

    def test_readable_opens_files_inside_a_private_folder(self):
        f = self.root / 'deploy' / 'serve.py'; f.write_text('x'); f.chmod(0o600)
        run = self.root / 'deploy' / 'run.sh'; run.write_text('x'); run.chmod(0o700)
        (self.root / 'deploy').chmod(0o700); self.root.chmod(0o755)
        secret = self.root / '.aihub' / 'state.json'; secret.write_text('{}'); secret.chmod(0o600)
        self.assertGreater(self.dd.readable(self.root, self.deploys), 0)
        self.assertEqual(self.root.stat().st_mode & 0o777, 0o700)
        self.assertEqual(f.stat().st_mode & 0o777, 0o644)
        self.assertEqual(run.stat().st_mode & 0o777, 0o755)
        self.assertEqual((self.root / 'deploy').stat().st_mode & 0o777, 0o755)
        self.assertEqual(secret.stat().st_mode & 0o777, 0o600)

    def test_readable_leaves_an_open_folder_elsewhere_alone(self):
        other = Path(self.tmp.name) / 'mine'; other.mkdir(); other.chmod(0o755)
        f = other / 'a.py'; f.write_text('x'); f.chmod(0o600)
        self.assertIsNone(self.dd.readable(other, self.deploys))
        self.assertEqual(f.stat().st_mode & 0o777, 0o600)

    def test_moves_out_of_the_earlier_stack_and_runs_the_check(self):
        ok, out = self.run_deploy(old=[('c1', 'fleet', 'fleet-web-1')])
        self.assertTrue(ok, out)
        order = [i for i, c in enumerate(self.calls) if c[:2] == ['stop', 'c1'] or ('up' in c and '--build' in c)
                 or ('run' in c and 'ready-check' in c) or c[:3] == ['rm', '-f', 'c1']]
        kinds = [self.calls[i][0] if self.calls[i][0] in ('stop', 'rm') else ('run' if 'run' in self.calls[i] else 'up') for i in order]
        self.assertEqual(kinds, ['stop', 'up', 'run', 'rm'])
        self.assertIn('--profile', self.has('run', 'ready-check')[0])
        self.assertFalse(self.has('down')); self.assertFalse([c for c in self.calls if 'fleet' in c and 'compose' in c])
        self.assertIn('old_data', out); self.assertIn('Moving this project out of fleet', out)
        self.assertEqual((self.root / '.aihub' / 'docker-deployed').read_text(), '7')

    def test_failed_check_fails_and_starts_the_old_container_again(self):
        ok, out = self.run_deploy(check_rc=1, old=[('c1', 'fleet', 'fleet-web-1')])
        self.assertFalse(ok)
        self.assertIn('Readiness check ready-check failed', out)
        self.assertTrue(self.has('logs', '--tail'))
        self.assertTrue([c for c in self.calls if c[:2] == ['start', 'c1']])
        self.assertFalse([c for c in self.calls if c[:1] == ['rm']])
        self.assertFalse((self.root / '.aihub' / 'docker-deployed').exists())

    def test_failed_start_adds_the_log_lines_and_runs_no_check(self):
        ok, out = self.run_deploy(up_rc=1)
        self.assertFalse(ok); self.assertIn('log lines', out)
        self.assertTrue(self.has('logs')); self.assertFalse(self.has('run'))

    def test_a_new_target_deploys_again_at_the_next_sync(self):
        aihub.save(aihub.AGENT_CONFIG, {'deploys': {'docker': True, 'docker_dir': str(self.deploys)},
                                        'projects': {'p1': {'dir': str(self.root), 'docker_stack': {'stack': 'fleet', 'mode': 'join'}}}})
        aihub.save(self.root / '.aihub' / 'state.json', {'project': 'p1', 'revision': 7, 'manifest': {}})
        (self.root / '.aihub' / 'docker-deployed').write_text('7')
        with patch.object(self.dd.shutil, 'which', return_value='/usr/bin/docker'), patch.object(aihub, 'pull'), \
             patch.object(aihub, 'remember_folder', create=True), patch.object(aihub, 'secret_env', return_value=({}, [])), \
             patch.object(self.dd, 'check_all', return_value=(['web'], [], [])), patch.object(self.dd, 'elsewhere', return_value=[]), \
             contextlib.redirect_stdout(io.StringIO()):
            status, out = self.dd.setup_task(aihub, {'project': 'p1', 'name': 'new'}, aihub.agent_config())
        self.assertEqual(status, 'done', out); self.assertIn('Moved from the stack fleet', out)
        self.assertTrue(self.dd.needs_deploy(self.root, 7))
        self.assertEqual(aihub.agent_config()['projects']['p1']['docker_stack'], {'stack': 'p1', 'mode': 'new'})

    def test_without_old_containers_nothing_is_stopped_or_removed(self):
        ok, out = self.run_deploy()
        self.assertTrue(ok, out)
        self.assertFalse([c for c in self.calls if c[:1] in (['stop'], ['rm'], ['start'])])


class DockerRecoveryTests(unittest.TestCase):
    """aihub-1.80.0 (hub 1.154.0, Work Log P0): after a failed start, each recovery command's result is checked and the earlier images are
    confirmed running and healthy before the output says so in one line "Recovery: ..."."""
    def setUp(self):
        self.dd = aihub.client_part('docker_deploy')
        self.calls = []

    def fake(self, answers):
        import subprocess
        def run(args, timeout=60, env=None, cwd=None):
            self.calls.append(args)
            for key, (code, out) in answers.items():
                if key in ' '.join(args):
                    return subprocess.CompletedProcess(args, code, out, '')
            return subprocess.CompletedProcess(args, 0, '', '')
        return patch.object(self.dd, '_docker', side_effect=run)

    class Hub:
        @staticmethod
        def secret_scrub(text, values): return text

    def recover(self, answers, before=(('app:latest', 'sha256:old'),)):
        out = []
        with self.fake(answers):
            state = self.dd._recover(out, [], self.Hub, ['compose', '-p', 's'], ['web'], list(before), None, None)
        return state, out

    def test_confirmed_when_the_earlier_image_runs_healthy(self):
        state, out = self.recover({'ps -a -q': (0, 'c1\n'), 'inspect': (0, '/s-web-1\tsha256:old\trunning\thealthy\n')})
        self.assertEqual(state, 'confirmed'); self.assertTrue(out[-1].startswith('Recovery: confirmed - '))

    def test_a_failed_image_restore_is_failed_not_confirmed(self):
        state, out = self.recover({'tag sha256:old': (1, 'no such image'), 'ps -a -q': (0, 'c1\n'),
                                   'inspect': (0, '/s-web-1\tsha256:new\trunning\t\n')})
        self.assertEqual(state, 'failed')
        self.assertIn('could not put back the image app:latest', out[-1]); self.assertIn('runs another image', out[-1])

    def test_an_unhealthy_restart_is_failed(self):
        state, out = self.recover({'--no-build': (1, 'container s-web-1 is unhealthy'), 'ps -a -q': (0, 'c1\n'),
                                   'inspect': (0, '/s-web-1\tsha256:old\trunning\tunhealthy\n')})
        self.assertEqual(state, 'failed'); self.assertIn('s-web-1 is unhealthy', out[-1])

    def test_unknown_when_the_services_cannot_be_listed(self):
        state, out = self.recover({'ps -a -q': (1, '')})
        self.assertEqual(state, 'unknown'); self.assertTrue(out[-1].startswith('Recovery: unknown - '))

    def test_a_first_deploy_stops_what_it_started(self):
        state, out = self.recover({}, before=())
        self.assertEqual(state, 'none'); self.assertIn(['compose', '-p', 's', 'stop', 'web'], self.calls)
        state, out = self.recover({' stop ': (1, 'error')}, before=())
        self.assertEqual(state, 'failed')

    def test_moved_containers_are_started_again_and_counted(self):
        moved = [dict(id='c9', stack='fleet', name='fleet-web-1', running=True)]
        out = []
        with self.fake({}):
            state = self.dd._recover(out, [], self.Hub, ['compose', '-p', 's'], ['web'], [], None, None, moved)
        self.assertEqual(state, 'confirmed'); self.assertIn(['start', 'c9'], self.calls)
        out = []
        with self.fake({'start c9': (1, 'no'), 'ps -a -q': (0, 'c1\n'), 'inspect': (0, '/s-web-1\tsha256:old\trunning\thealthy\n')}):
            state = self.dd._recover(out, [], self.Hub, ['compose', '-p', 's'], ['web'], [('app:latest', 'sha256:old')], None, None, moved)
        self.assertEqual(state, 'failed'); self.assertIn('fleet-web-1 in the earlier stack fleet did not start again', out[-1])


if __name__ == '__main__':
    unittest.main()


class DockerPreviewTests(unittest.TestCase):
    """aihub-1.81.0 (hub 1.163.0): previews of a board task's candidate. Ports only on 127.0.0.1, sample-data flags, the local addresses in
    the answer, and a teardown that takes down only a preview."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        for name, value in (('CONFIG', base / 'config.json'), ('AGENT_CONFIG', base / 'agent.json')):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        self.base = base / 'deploys'; self.root = (self.base / 'pv1').resolve(); (self.root / '.aihub').mkdir(parents=True)
        self.dd = aihub.client_part('docker_deploy')

    def test_the_compose_file_is_rewritten_for_a_private_preview(self):
        cfg = {'name': 'x', 'services': {'web': {'image': 'nginx', 'ports': [{'target': 80, 'published': '8080', 'host_ip': '0.0.0.0', 'protocol': 'tcp'}],
                                                 'environment': ['A=1']},
                                         'db': {'image': 'postgres', 'environment': {'B': '2'}}}}
        got = self.dd.preview_compose(cfg)
        self.assertEqual(got['services']['web']['ports'], [{'target': 80, 'protocol': 'tcp', 'host_ip': '127.0.0.1'}])   # Docker picks the port
        self.assertEqual(got['services']['web']['environment'], {'A': '1', 'AIHUB_PREVIEW': '1', 'AIHUB_SYNTHETIC_DATA': '1'})
        self.assertEqual(got['services']['db']['environment']['B'], '2'); self.assertNotIn('ports', got['services']['db'])
        self.assertNotIn('name', got); self.assertEqual(cfg['services']['web']['ports'][0]['published'], '8080')   # the original is untouched
        self.assertEqual(self.dd.preview_compose({'services': {'w': {'ports': ['8000:80']}}})['services']['w']['ports'], ['127.0.0.1::80'])

    def test_addresses_come_from_compose_ps(self):
        ps = json.dumps({'Service': 'web', 'Publishers': [{'URL': '127.0.0.1', 'PublishedPort': 49153, 'TargetPort': 80}, {'URL': '', 'PublishedPort': 0}]})
        with patch.object(self.dd, '_docker', return_value=aihub.subprocess.CompletedProcess([], 0, ps + '\n', '')):
            self.assertEqual(self.dd.preview_addresses('pv1', []), ['http://127.0.0.1:49153 (web)'])

    def test_setup_named_preview_marks_the_entry(self):
        import shutil; shutil.rmtree(self.root)   # a fresh preview: the folder does not exist yet
        conf = {'deploys': {'docker': True, 'docker_dir': str(self.base)}, 'projects': {}}
        aihub.save(aihub.AGENT_CONFIG, conf)
        with patch.object(self.dd.shutil, 'which', return_value='/usr/bin/docker'), patch.object(aihub, 'pull'), \
             patch.object(aihub, 'secret_env', return_value=({}, [])), patch.object(self.dd, 'check_all', return_value=(['web'], [], [])), \
             patch.object(self.dd, 'elsewhere', return_value=[]), patch.object(aihub, 'remember_folder'):
            status, out = aihub.handle_task({'id': 't', 'kind': 'deploy_setup', 'name': 'preview', 'project': 'pv1', 'revision': None}, conf)
        self.assertEqual(status, 'done', out)
        self.assertEqual(aihub.agent_config()['projects']['pv1']['docker_stack'], {'stack': 'pv1', 'mode': 'new', 'preview': True})

    def test_teardown_takes_down_only_a_preview(self):
        calls = []
        def docker(args, **kw):
            calls.append(args); return aihub.subprocess.CompletedProcess(args, 0, 'Removed', '')
        conf = {'deploys': {'docker': True, 'docker_dir': str(self.base)},
                'projects': {'pv1': {'dir': str(self.root), 'docker_stack': {'stack': 'pv1', 'mode': 'new', 'preview': True}},
                             'real': {'dir': str(self.base / 'real'), 'docker_stack': {'stack': 'real', 'mode': 'new'}}}}
        aihub.save(aihub.AGENT_CONFIG, conf)
        with patch.object(self.dd, '_docker', side_effect=docker):
            status, out = aihub.handle_task({'id': 't', 'kind': 'deploy_teardown', 'name': 'preview', 'project': 'real'}, conf)
            self.assertEqual(status, 'skipped'); self.assertEqual(calls, [])   # never a project that is not a preview
            status, out = aihub.handle_task({'id': 't', 'kind': 'deploy_teardown', 'name': 'preview', 'project': 'pv1'}, conf)
        self.assertEqual(status, 'done', out)
        self.assertEqual(calls[0][:3], ['compose', '-p', 'pv1']); self.assertIn('down', calls[0]); self.assertIn('--volumes', calls[0])
        self.assertFalse(self.root.exists()); self.assertNotIn('pv1', aihub.agent_config()['projects']); self.assertIn('real', aihub.agent_config()['projects'])


class DockerReleaseTests(unittest.TestCase):
    """aihub-1.82.0 (hub 1.165.0): release safeguards on the computer. The images each live revision runs are noted, a live deploy is
    watched for the minutes the hub names, and a rollback puts back a noted revision's images and confirms them."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        base = Path(self.tmp.name)
        for name, value in (('CONFIG', base / 'config.json'), ('AGENT_CONFIG', base / 'agent.json')):
            p = patch.object(aihub, name, value); p.start(); self.addCleanup(p.stop)
        self.root = (base / 'p1').resolve(); (self.root / '.aihub').mkdir(parents=True); (self.root / 'deploy').mkdir()
        (self.root / 'deploy' / 'compose.yaml').write_text('services: {web: {image: app}}\n')
        (self.root / '.aihub' / 'docker-override.yaml').write_text('{}')
        self.dd = aihub.client_part('docker_deploy')
        self.conf = {'deploys': {'docker': True}, 'projects': {'p1': {'dir': str(self.root), 'docker_stack': {'stack': 'p1', 'mode': 'new'}}}}

    def done(self, out=''):
        return aihub.subprocess.CompletedProcess([], 0, out, '')

    def test_the_images_of_each_live_revision_are_noted(self):
        def docker(args, **kw):
            if args[-2:] == ['ps', '-q'] or 'ps' in args: return self.done('c1\n')
            return self.done('web\tapp:latest\tsha256:img' + str(len(self.dd.history(self.root))) + '\n')
        with patch.object(self.dd, '_docker', side_effect=docker):
            for rev in range(1, 8):
                self.dd.remember(self.root, rev, ['compose', '-p', 'p1'], ['web'])
        h = self.dd.history(self.root)
        self.assertEqual(sorted(h, key=int), ['3', '4', '5', '6', '7'])   # the last five
        self.assertEqual(h['7']['web'][0], 'app:latest')

    def test_a_watch_reports_a_service_that_stays_unhealthy(self):
        looks = iter([{'web': ('running', 'healthy'), 'db': ('running', '')}, {'web': ('running', 'unhealthy'), 'db': ('running', '')},
                      {'web': ('running', 'unhealthy'), 'db': ('running', '')}])
        clock = iter(range(0, 10000, 15))
        with patch.object(self.dd, '_states', side_effect=lambda *a, **k: next(looks)), patch.object(self.dd, '_sleep'), \
             patch.object(self.dd, '_now', side_effect=lambda: next(clock)):
            status, out = aihub.handle_task({'id': 't', 'kind': 'deploy_observe', 'name': '10', 'project': 'p1'}, self.conf)
        self.assertEqual(status, 'failed'); self.assertIn('Unhealthy: web running unhealthy', out); self.assertNotIn('db', out.split('Observation')[0])

    def test_a_watch_passes_when_every_service_stays_healthy_and_one_blip_is_forgiven(self):
        looks = iter([{'web': ('running', 'healthy')}, {'web': ('restarting', '')}] + [{'web': ('running', 'healthy')}] * 10)
        clock = iter(range(0, 10000, 15))
        with patch.object(self.dd, '_states', side_effect=lambda *a, **k: next(looks)), patch.object(self.dd, '_sleep'), \
             patch.object(self.dd, '_now', side_effect=lambda: next(clock)):
            status, out = aihub.handle_task({'id': 't', 'kind': 'deploy_observe', 'name': '1', 'project': 'p1'}, self.conf)
        self.assertEqual(status, 'done', out); self.assertIn('Observation: passed', out)
        self.assertEqual(aihub.handle_task({'id': 't', 'kind': 'deploy_observe', 'name': '0', 'project': 'p1'}, self.conf)[0], 'failed')

    def test_a_rollback_puts_back_a_noted_revision_and_confirms_it(self):
        (self.root / '.aihub' / 'docker-history.json').write_text(json.dumps({'4': {'web': ['app:latest', 'sha256:old']}}))
        calls = []
        def docker(args, **kw):
            calls.append(args)
            if args[0] == 'inspect': return self.done('/p1-web-1\tsha256:old\trunning\thealthy\n')
            if 'ps' in args: return self.done('c1\n')
            return self.done()
        with patch.object(self.dd, '_docker', side_effect=docker), patch.object(aihub, 'secret_env', return_value=({}, [])):
            status, out = aihub.handle_task({'id': 't', 'kind': 'deploy_rollback', 'name': 'r4', 'project': 'p1'}, self.conf)
            self.assertEqual(status, 'done', out); self.assertIn('Recovery: confirmed', out)
            self.assertIn(['tag', 'sha256:old', 'app:latest'], calls)
            calls.clear()
            status, out = aihub.handle_task({'id': 't', 'kind': 'deploy_rollback', 'name': 'r3', 'project': 'p1'}, self.conf)
        self.assertEqual(status, 'failed'); self.assertIn('No images are noted', out); self.assertEqual(calls, [])
