"""Which kind of install an update works on: the hub's source with a domain of its own (setup.py domain), a source folder without a record, and a
hub without Docker (host_stack.py). A packaged install without update.json is test_flows.py's and stays as it was."""
import json
import os
import shutil
import tempfile
import unittest
import unittest.mock
from pathlib import Path
from types import SimpleNamespace

from updater import config, flows, install_state, versions
from updater.host_stack import HostStack
from updater.stack import Stack, StackError

from . import helpers

NEW, OLD = 'b' * 40, 'a' * 40
DOMAIN_ENV = 'AI_HUB_DOMAIN=hub.example.com\nAI_HUB_ORIGIN=https://hub.example.com\n'


def source(folder, version, **files):
    """The hub's source as GitHub's ZIP holds it: it can build the package, and no manifest lists its files."""
    folder = Path(folder)
    contents = {'server.py': f"VERSION='{version}'\n", 'release/build_package.py': '# builds the package\n', 'compose.standalone.yaml': 'services: {}\n',
                'compose.yaml': 'name: someone-elses\n', 'app.py': 'one\ntwo\nthree\nfour\n', **files}
    for name, text in contents.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(text)
    return folder


class SourceInstallTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.tmp, True)
        self.hub = helpers.FakeGitHub(); self.addCleanup(self.hub.close)
        self.root = source(self.tmp / 'install', '1.0.0')
        self.state = self.tmp / 'docker.json'
        self.state.write_text(json.dumps(dict(images={'hubtest:local': '1.0.0'}, volumes={'hubtest_data': {'db.txt': 'mine'}, 'hubtest_secrets': {'t': 's'}}, running='1.0.0')))
        before = os.environ.get('FAKE_DOCKER_STATE'); os.environ['FAKE_DOCKER_STATE'] = str(self.state)
        self.addCleanup(lambda: os.environ.pop('FAKE_DOCKER_STATE') if before is None else os.environ.__setitem__('FAKE_DOCKER_STATE', before))
        self.said = []

    def publish(self, version, sha, folder):
        """Release `version`, whose tag is commit `sha` holding `folder`, with a package asset that must not be used for a source folder."""
        package = helpers.make_package(self.tmp / ('package-' + version), version, 990, {'only-in-the-package.txt': 'x'})
        self.hub.publish_commit(sha, folder, self.tmp, branch='head-' + version)
        self.hub.publish_release(version, helpers.zip_folder(package, self.tmp / (version + '.zip')), folder if (folder / 'SOURCE.json').is_file() else package)
        self.hub.raw(f'/repos/o/r/contents/server.py?ref={version}', (folder / 'server.py').read_bytes())
        self.hub.routes.pop(f'/repos/o/r/contents/SOURCE.json?ref={version}', None)
        self.hub.json(f'/repos/o/r/commits/{version}', {'sha': sha})

    def settings(self, kind='domain'):
        config.save(self.root, config.for_kind(self.root, kind))
        cfg = helpers.settings(self.root, self.hub.url)
        if kind == 'domain':
            self.assertEqual((config.load(self.root)['compose'], cfg['health_service'], cfg['layout']),
                             (['docker', 'compose', '-f', 'compose.standalone.yaml'], 'ai-hub', 'source'))
            cfg['compose'] = [*cfg['compose'], '-f', 'compose.standalone.yaml']
        return cfg

    def apply(self, cfg, **more):
        return flows.apply(self.root, cfg, say=self.said.append, **more)

    def new(self, **files):
        folder = source(self.tmp / 'new', '1.1.0', **files)
        (folder / 'SOURCE.json').write_text('{}')
        self.publish('1.1.0', NEW, folder)
        (folder / 'SOURCE.json').unlink()
        self.hub.publish_tree(NEW, folder)
        self.hub.raw(f'/codeload/{NEW}', helpers.zip_folder(folder, self.tmp / 'n.zip', top='o-r-bbbbbbb'))
        self.hub.json('/repos/o/r/releases?per_page=100', [])
        return folder

    def test_a_domain_install_updates_its_own_stack_from_the_release_source_and_keeps_edits(self):
        (self.root / '.env').write_text(DOMAIN_ENV)
        self.assertTrue(install_state.begin(self.root, versions.read(self.root)))
        self.assertFalse(install_state.begin(self.root, versions.read(self.root)))   # recorded once
        cfg = self.settings()
        self.assertNotIn('.env', install_state.load(self.root)['files'])
        (self.root / 'app.py').write_text('one\ntwo\nthree\nfour, mine\n')
        self.new(**{'app.py': 'one, new\ntwo\nthree\nfour\n', 'added.txt': 'new'})
        self.assertEqual(self.apply(cfg), flows.UP_TO_DATE, self.said)
        self.assertEqual((self.root / 'app.py').read_text(), 'one, new\ntwo\nthree\nfour, mine\n')
        self.assertEqual(versions.read(self.root)['version'], '1.1.0'); self.assertTrue((self.root / 'added.txt').is_file())
        self.assertFalse((self.root / 'only-in-the-package.txt').exists()); self.assertEqual((self.root / '.env').read_text(), DOMAIN_ENV)
        state = json.loads(self.state.read_text())
        self.assertEqual(state['running'], '1.1.0'); self.assertEqual(set(state['files']), {'compose.standalone.yaml'})
        self.assertIn(' 1 file(s) with changes made here were kept.', self.said[-1])

    def test_a_source_folder_nobody_recorded_takes_the_original_files_from_its_own_release(self):
        (self.root / 'MANIFEST.sha256').write_text('0' * 64 + '  app.py\n')   # what the hub's source carried until 1.232.0: a list of old files
        (self.root / 'app.py').write_text('one\ntwo\nthree\nfour, mine\n')
        old = source(self.tmp / 'old', '1.0.0')
        (old / 'MANIFEST.sha256').write_text('0' * 64 + '  app.py\n'); (old / 'SOURCE.json').write_text('{}')
        self.publish('1.0.0', OLD, old)
        cfg = self.settings()
        self.new(**{'app.py': 'one, new\ntwo\nthree\nfour\n'})
        releases = [{'tag_name': '1.0.0', 'name': '1.0.0', 'assets': []}]
        self.hub.json('/repos/o/r/releases?per_page=100', releases)
        (old / 'SOURCE.json').unlink(); self.hub.publish_tree(OLD, old)
        self.hub.raw(f'/codeload/{OLD}', helpers.zip_folder(old, self.tmp / 'o.zip', top='o-r-aaaaaaa'))
        self.assertEqual(self.apply(cfg), flows.UP_TO_DATE, self.said)
        self.assertEqual((self.root / 'app.py').read_text(), 'one, new\ntwo\nthree\nfour, mine\n')
        self.assertFalse((self.root / 'MANIFEST.sha256').exists())   # the old list is not carried any more

    def test_a_domain_install_without_settings_stops_before_anything_changes_and_says_what_to_run(self):
        (self.root / '.env').write_text(DOMAIN_ENV)
        stack = Stack(self.root, config.load(self.root), run=lambda *a, **k: self.fail('nothing runs'))
        with self.assertRaisesRegex(StackError, 'configure --kind domain'):
            stack.ready()
        (self.root / '.env').write_text('AI_HUB_PORT=9090\nAI_HUB_ORIGIN=http://localhost:9090\n')   # the package's own .env
        self.assertFalse(Stack(self.root, config.load(self.root))._other_stack())
        (self.root / '.env').write_text(DOMAIN_ENV + 'COMPOSE_FILE=compose.standalone.yaml\n')
        self.assertFalse(Stack(self.root, config.load(self.root))._other_stack())

    def test_a_package_keeps_the_settings_it_had(self):
        folder = helpers.make_package(self.tmp / 'package', '1.0.0', 5, {'compose.yaml': 'x'})
        cfg = config.load(folder)
        self.assertEqual((cfg['kind'], cfg['layout'], cfg['compose'], cfg['health_service']), ('docker', 'package', ['docker', 'compose'], 'hub'))
        self.assertEqual(config.for_kind(folder, 'domain')['layout'], 'package')
        self.assertEqual(set(install_state.current(folder)['files']), {'server.py', 'SOURCE.json', 'compose.yaml', 'MANIFEST.sha256'})
        for bad in (dict(kind='podman'), dict(layout='zip'), dict(host_config=3)):
            with self.assertRaises(ValueError):
                config.validate(dict(cfg, **bad))


class HostStackTests(unittest.TestCase):
    """The parts that need no running hub; hub_tests/install_paths_cases.py updates a real one."""
    def setUp(self):
        self.root = Path(tempfile.mkdtemp()); self.addCleanup(shutil.rmtree, self.root, True)
        self.data = self.root / 'elsewhere' / 'data'; self.data.mkdir(parents=True)
        self.calls = []
        self.unit = f'ActiveState=active\nUnitFileState=enabled\nExecStart={{ path=python ; argv[]=python {self.root.resolve()}/deploy/host/host.py run }}\n'
        self.stack = HostStack(self.root, dict(config.load(self.root), kind='host'), run=self.run_words, sleep=lambda s: None)
        self.up = {'ok': True, 'version': '1'}
        self.stack.answer = lambda: self.up

    def run_words(self, words, **kw):
        self.calls.append(words)
        out = json.dumps(dict(host='127.0.0.1', port=1, origin='x', data_dir=str(self.data))) if words[-1] == 'settings' else self.unit if 'show' in words else ''
        if words[:3] == ['systemctl', '--user', 'stop']:
            self.up = None
        return SimpleNamespace(returncode=0, stdout=out, stderr='')

    def test_its_own_systemd_entry_is_stopped_and_started_and_another_hub_is_not_touched(self):
        with unittest.mock.patch('shutil.which', return_value='/usr/bin/systemctl'), unittest.mock.patch('sys.platform', 'linux'):
            self.stack.ready(); self.assertTrue(self.stack.managed)
            self.stack.stop(); self.stack.up(build=False)
            self.assertIn(['systemctl', '--user', 'stop', 'aihub-host.service'], self.calls); self.assertIn(['systemctl', '--user', 'start', 'aihub-host.service'], self.calls)
            self.unit = self.unit.replace(str(self.root.resolve()), '/another/folder'); self.up = {'ok': True}
            with self.assertRaisesRegex(StackError, 'Stop it first'):
                self.stack.ready()

    def test_requirements_are_installed_only_when_the_update_changed_them(self):
        self.up = None
        (self.root / 'requirements.txt').write_text('a==1\n')
        with unittest.mock.patch('shutil.which', return_value=None):
            self.stack.ready()
        self.stack.up(build=True); self.assertFalse([c for c in self.calls if 'pip' in c]); self.assertIn('host.py run', self.stack.note)
        (self.root / 'requirements.txt').write_text('a==2\n')
        self.stack.up(build=True); self.assertEqual(len([c for c in self.calls if 'pip' in c]), 1)

    def test_the_data_folder_is_saved_privately_and_put_back_and_the_hubs_backups_stay(self):
        (self.data / 'aihub.sqlite3').write_text('before'); (self.data / 'blobs').mkdir(); (self.data / 'blobs' / 'b').write_text('b')
        (self.data / 'backups').mkdir(); (self.data / 'backups' / 'one').write_text('kept')
        saved = self.root / 'snap'
        self.stack.save_volume('data', '', saved, 'data.tgz')
        if os.name != 'nt':
            self.assertEqual([oct(p.stat().st_mode & 0o777) for p in (saved, saved / 'data.tgz')], ['0o700', '0o600'])
        (self.data / 'aihub.sqlite3').write_text('after'); (self.data / 'new.txt').write_text('x'); (self.data / 'backups' / 'two').write_text('later')
        self.stack.load_volume('data', '', saved, 'data.tgz')
        self.assertEqual({p.relative_to(self.data).as_posix(): p.read_text() for p in self.data.rglob('*') if p.is_file()},
                         {'aihub.sqlite3': 'before', 'blobs/b': 'b', 'backups/one': 'kept', 'backups/two': 'later'})
        (saved / 'data.tgz').write_bytes(b'broken')
        with self.assertRaises(Exception):
            self.stack.load_volume('data', '', saved, 'data.tgz')
        self.assertEqual((self.data / 'aihub.sqlite3').read_text(), 'before')   # a damaged copy changes nothing


if __name__ == '__main__':
    unittest.main()
