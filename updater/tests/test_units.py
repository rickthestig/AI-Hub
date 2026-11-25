"""Versions, package checks, settings and the download rules, one piece at a time."""
import json
import stat
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path

from updater import config, package, snapshot, stack, versions, web
from updater.tests import helpers


class VersionTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(versions.parse('1.16.4'), (1, 16, 4))
        self.assertEqual(versions.parse('v2.1'), (2, 1, 0))
        self.assertGreater(versions.parse('1.10.0'), versions.parse('1.9.9'))
        with self.assertRaises(ValueError):
            versions.parse('latest')

    def test_server_version_wins_and_revision_breaks_ties(self):
        found = versions.describe("VERSION='1.16.4'  # note\n", '{"source_revision": 81, "version": "9.9.9"}')
        self.assertEqual(found, {'version': '1.16.4', 'revision': 81})
        self.assertTrue(versions.newer({'version': '1.16.4', 'revision': 82}, found))
        self.assertFalse(versions.newer({'version': '1.16.4', 'revision': 81}, found))
        self.assertTrue(versions.newer({'version': '1.17.0', 'revision': None}, found))
        self.assertFalse(versions.newer({'version': '1.7.0', 'revision': 200}, found))

    def test_old_package_without_revision(self):
        self.assertEqual(versions.describe("VERSION='1.7.0'\n", 'not json'), {'version': '1.7.0', 'revision': None})

    def test_folder_without_a_package(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, 'no AI Workspace Hub package'):
            versions.read(tmp)


class PackageTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def zip_with(self, name, data=b'x', mode=None):
        archive = self.tmp / 'p.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            info = zipfile.ZipInfo(name)
            if mode is not None:
                info.external_attr = mode << 16
            z.writestr(info, data)
        return archive

    def test_unsafe_names_are_refused(self):
        for name in ('../evil.py', '/etc/passwd', 'a/../../b', 'C:/x', 'a\\b'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                package.extract(self.zip_with(name), self.tmp / ('out' + str(abs(hash(name)))), 10 ** 6)

    def test_links_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'link'):
            package.extract(self.zip_with('x/link', b'/etc/passwd', stat.S_IFLNK | 0o777), self.tmp / 'out', 10 ** 6)

    def test_size_limit(self):
        with self.assertRaisesRegex(ValueError, 'larger'):
            package.extract(self.zip_with('big.bin', b'0' * 5000), self.tmp / 'out', 1000)

    def test_manifest_checks(self):
        root = helpers.make_package(self.tmp / 'pkg', '1.0.0', 1, {'a.txt': 'a'})
        self.assertIn('a.txt', package.verify(root))
        (root / 'a.txt').write_text('b')
        self.assertEqual(package.changed(root, package.read_manifest(root)), ['a.txt'])
        (root / package.MANIFEST).write_text('0' * 64 + '  ../outside\n')
        with self.assertRaises(ValueError):
            package.read_manifest(root)

    def test_root_is_found_once(self):
        helpers.make_package(self.tmp / 'top' / 'pkg', '1.0.0', 1, {})
        self.assertEqual(package.find_root(self.tmp / 'top'), self.tmp / 'top' / 'pkg')
        helpers.make_package(self.tmp / 'top' / 'other', '1.0.0', 1, {})
        with self.assertRaises(ValueError):
            package.find_root(self.tmp / 'top')


class ConfigTests(unittest.TestCase):
    def test_defaults_and_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(config.load(tmp)['repo'], 'rickthestig/AI-Hub')
            (Path(tmp) / 'update.json').write_text(json.dumps({'source': 'branch', 'keep_snapshots': 5}))
            cfg = config.load(tmp)
            self.assertEqual((cfg['source'], cfg['keep_snapshots']), ('branch', 5))
            (Path(tmp) / 'update.json').write_text(json.dumps({'sauce': 'x'}))
            with self.assertRaisesRegex(ValueError, 'Unknown settings'):
                config.load(tmp)

    def test_refused_values(self):
        base = json.loads(config.DEFAULTS.read_text())
        for change in ({'repo': 'not a repo'}, {'api': 'http://example.com'}, {'asset': '../x.zip'},
                       {'branch': '../main'}, {'keep_snapshots': 0}, {'docker': []}, {'backup_volumes': 'yes'}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                config.validate(dict(base, **change))


class WebTests(unittest.TestCase):
    def setUp(self):
        self.github = helpers.FakeGitHub()
        self.addCleanup(self.github.close)

    def test_redirect_off_github_is_refused(self):
        self.github.redirect('/asset', 'https://evil.example/pkg.zip')
        client = web.Client(self.github.url)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, 'not a GitHub address'):
            client.download(self.github.url + '/asset', Path(tmp) / 'x', 1000)

    def test_token_goes_only_to_the_api_host(self):
        self.github.json('/repos/o/r', {'default_branch': 'main'})
        client = web.Client(self.github.url, 'secret-token')
        client.json('/repos/o/r')
        self.assertEqual(self.github.seen[-1][1].get('Authorization'), 'Bearer secret-token')
        client.allowed.add('localhost')  # stands in for a GitHub download host
        self.github.redirect('/asset', self.github.url.replace('127.0.0.1', 'localhost') + '/file')
        self.github.raw('/file', b'data')
        with tempfile.TemporaryDirectory() as tmp:
            client.download(self.github.url + '/asset', Path(tmp) / 'x', 1000)
        self.assertEqual(self.github.seen[-1][0], '/file')
        self.assertNotIn('Authorization', self.github.seen[-1][1])

    def test_download_limit_and_404(self):
        self.github.raw('/big', b'0' * 3000)
        client = web.Client(self.github.url)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ValueError, 'limit'):
            client.download(self.github.url + '/big', Path(tmp) / 'x', 1000)
        self.assertIsNone(client.json('/repos/o/missing'))


class StackTests(unittest.TestCase):
    def test_a_hung_health_check_is_a_failure_not_a_crash(self):
        def run(words, **kw):
            raise subprocess.TimeoutExpired(words, kw.get('timeout'))
        cfg = dict(json.loads(config.DEFAULTS.read_text()), health_timeout_seconds=0)
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(stack.StackError, 'did not report healthy'):
            stack.Stack(tmp, cfg, run=run, sleep=lambda s: None).health()


class SnapshotTests(unittest.TestCase):
    def test_rollback_tag_keeps_registry_ports(self):
        self.assertEqual(snapshot.rollback_tag('ai-workspace-test:local', '20261125T0400Z-1.16.4'),
                         'ai-workspace-test:rollback-20261125T0400Z-1.16.4')
        self.assertEqual(snapshot.rollback_tag('host:5000/hub', 'x y'), 'host:5000/hub:rollback-x-y')

    def test_a_damaged_snapshot_record_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            good, bad = snapshot.home(tmp) / '2', snapshot.home(tmp) / '1'
            good.mkdir(parents=True), bad.mkdir()
            snapshot._write(good, {'complete': True, 'used': False})
            (bad / 'snapshot.json').write_text('{"complete": tr')
            self.assertEqual(snapshot.listed(tmp), [good])


if __name__ == '__main__':
    unittest.main()
